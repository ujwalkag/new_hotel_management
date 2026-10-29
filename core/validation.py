"""Shared input checks for the desktop JSON APIs."""
import json
import logging
import re
from datetime import date, time
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Q as models_Q
from django.utils.translation import gettext
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)


def validate_payload(data):
    from .models import (
        GSTRate,
        MenuCategory,
        MenuItem,
        PartyAccessory,
        PartyHall,
        Room,
        RoomType,
    )

    references = {
        'gst_rate_id': GSTRate, 'menu_item_id': MenuItem, 'category_id': MenuCategory,
        'room_id': Room, 'room_type_id': RoomType, 'hall_id': PartyHall,
        'accessory_id': PartyAccessory,
    }
    amounts = {
        'price', 'price_per_night', 'price_per_hour', 'advance_paid', 'custom_charges',
        'percentage',
    }
    integers = {'quantity', 'members', 'capacity', 'display_order'}
    dates = {'check_in_date', 'check_out_date', 'party_date'}
    lists = {'items', 'menu_items', 'accessories', 'item_updates'}
    for key, value in data.items():
        if key in lists:
            if not isinstance(value, list) or len(value) > 500 or any(not isinstance(v, dict) for v in value):
                raise ValueError(gettext('%(field)s must be a list of at most 500 objects.') % {'field': gettext(key)})
            for entry in value:
                validate_payload(entry)
        elif key in references or key == 'id' or key.endswith('_id'):
            if value in (None, '') and key != 'menu_item_id':
                continue
            if isinstance(value, bool) or not str(value).isdigit() or not 0 < int(value) <= 2147483647:
                raise ValueError(gettext('%(field)s must be a positive integer.') % {'field': gettext(key)})
            if key in references and not references[key].objects.filter(pk=value).exists():
                raise ValueError(gettext('%(field)s does not refer to an existing record.') % {'field': gettext(key)})
        elif key in amounts:
            try:
                amount = Decimal(str(value))
            except (InvalidOperation, TypeError, ValueError):
                raise ValueError(gettext('%(field)s must be a valid amount.') % {'field': gettext(key)})
            maximum = Decimal(100) if key == 'percentage' else Decimal('99999999.99')
            if not amount.is_finite() or not 0 <= amount <= maximum or amount.as_tuple().exponent < -2:
                raise ValueError(gettext('%(field)s must be nonnegative, finite, within range and have at most 2 decimals.') % {'field': gettext(key)})
        elif key in integers:
            minimum = 0 if key == 'display_order' else 1
            if (isinstance(value, bool) or not str(value).isdigit()
                    or not minimum <= int(value) <= 100000):
                raise ValueError(gettext('%(field)s must be an integer between %(minimum)s and 100000.') % {
                    'field': gettext(key), 'minimum': minimum,
                })
        elif key in dates:
            if not isinstance(value, str):
                raise TypeError(gettext('%(field)s must be an ISO date string.') % {'field': gettext(key)})
            if value not in (None, ''):
                try:
                    date.fromisoformat(value)
                except ValueError as exc:
                    raise ValueError(gettext('%(field)s must be an ISO date string.') % {'field': gettext(key)}) from exc
        elif key == 'party_time':
            if value not in (None, ''):
                try:
                    time.fromisoformat(value)
                except ValueError as exc:
                    raise ValueError(gettext('Enter a valid time.')) from exc
        elif key.startswith(('is_', 'has_')):
            if not isinstance(value, bool):
                raise ValueError(gettext('%(field)s must be true or false.') % {'field': gettext(key)})
        elif not isinstance(value, str):
            raise ValueError(gettext('%(field)s must be text.') % {'field': gettext(key)})
        elif len(value) > 12000:
            raise ValueError(gettext('%(field)s is too long.') % {'field': gettext(key)})
    if data.get('language', 'en') not in ('en', 'hi'):
        raise ValueError(gettext('language must be en or hi.'))
    if ('price' in data and 'quantity' in data
            and Decimal(str(data['price'])) * int(data['quantity']) > Decimal('9999999999.99')):
        raise ValueError(gettext('Line total exceeds the supported billing range.'))
    if 'guest_aadhaar' in data:
        value = data['guest_aadhaar']
        if len(value) != 12 or not value.isascii() or not value.isdigit():
            raise ValueError(gettext('Aadhaar must contain 12 digits (format check only).'))
    if (data.get('check_in_date') and data.get('check_out_date')
            and date.fromisoformat(data['check_out_date']) <= date.fromisoformat(data['check_in_date'])):
        raise ValueError(gettext('Check-out must be after check-in.'))


class DesktopApiMiddleware(MiddlewareMixin):
    def process_view(self, request, view_func, view_args, view_kwargs):
        if request.path.startswith('/api/assistant/'):
            # Agent payloads have their own strict schemas; CSRF and PIN auth still apply.
            return None
        if (not request.path.startswith('/api/') and request.path != '/auth/change-pin/') or request.method == 'GET':
            return None
        if request.method != 'POST':
            return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)
        try:
            try:
                data = json.loads(request.body or b'{}')
            except (ValueError, UnicodeError) as exc:
                raise ValueError(gettext('Invalid JSON body.')) from exc
            if not isinstance(data, dict):
                raise TypeError(gettext('JSON body must be an object.'))
            validate_payload(data)
            error = validate_workflow(request.path, data)
            if error:
                raise ValueError(error)
        except (ValueError, TypeError, UnicodeError) as exc:
            return JsonResponse({'success': False, 'error': str(exc)}, status=400)
        request.api_data = data
        return None

    def process_exception(self, request, exception):
        if request.path.startswith('/api/'):
            if isinstance(exception, ValidationError):
                logger.warning('Invalid desktop write on %s: %s', request.path, exception)
                return JsonResponse({'success': False, 'error': '; '.join(exception.messages)}, status=400)
            if isinstance(exception, IntegrityError):
                logger.warning('Conflicting desktop write on %s: %s', request.path, exception)
                return JsonResponse({
                    'success': False, 'error': gettext('This change conflicts with an existing record. Refresh and retry.'),
                }, status=409)
            if isinstance(exception, OperationalError) and 'locked' in str(exception).lower():
                logger.warning('Desktop database busy on %s', request.path)
                return JsonResponse({'success': False, 'error': gettext('Database busy. Please retry.')}, status=409)
        return None


def validate_workflow(path, data):
    from .models import MenuItem, PartyBooking, Room, RoomBooking, UpcomingBooking

    if 'items' in data and not data['items']:
        return gettext('At least one item is required.')
    if data.get('gst_rate_id'):
        from .models import GSTRate
        if not GSTRate.objects.filter(pk=data['gst_rate_id'], is_active=True).exists():
            return gettext('GST rate is inactive.')
    for key in ('items', 'menu_items'):
        for item in data.get(key, []):
            if not item.get('menu_item_id') and not item.get('item_name_en', '').strip():
                return gettext('Each item requires a menu item or an explicit item name.')
            if 'price' not in item and not path.startswith('/api/party/'):
                return gettext('Each item requires a price.')
            if (not re.fullmatch(r'/api/bill/\d+/update/', path)
                    and item.get('menu_item_id') and not MenuItem.objects.filter(
                    pk=item['menu_item_id'], is_available=True, category__is_active=True).exists()):
                return gettext('Menu item is unavailable.')
    if data.get('menu_item_id') and not MenuItem.objects.filter(
            pk=data['menu_item_id'], is_available=True, category__is_active=True).exists():
        return gettext('Menu item is unavailable.')
    from .models import PartyAccessory, PartyHall
    for entry in data.get('accessories', []):
        if not entry.get('accessory_id') or not PartyAccessory.objects.filter(
                pk=entry['accessory_id'], is_active=True).exists():
            return gettext('Accessory is missing or inactive.')
    if data.get('hall_id') and not PartyHall.objects.filter(pk=data['hall_id'], is_active=True).exists():
        return gettext('Hall is inactive.')
    if path.endswith('/menu-items/') and not data.get('items'):
        return gettext('At least one menu item is required.')
    if 'room_category' in data and data['room_category'] not in ('ac', 'non_ac'):
        return gettext('Invalid room category.')
    if data.get('default_language', 'en') not in ('en', 'hi'):
        return gettext('Invalid default language.')
    if '/room-booking/' in path:
        match = re.search(r'/room-booking/(\d+)/', path)
        if (match and not path.endswith('/checkout/')
                and RoomBooking.objects.filter(pk=match[1]).exclude(status='active').exists()):
            return gettext('Stay is closed.')
    party = None
    match = re.search(r'/party/(\d+)/', path)
    if match:
        party = PartyBooking.objects.filter(pk=match[1], is_deleted=False).first()
        if party and (party.bill_id or party.status == 'cancelled') and not path.endswith('/generate-bill/'):
            return gettext('Party is closed.')
    if path.startswith('/api/party/') and path.endswith(('/create/', '/update/')):
        kind = data.get('booking_type', party.booking_type if party else 'without_hall')
        if kind not in dict(PartyBooking.BOOKING_TYPE_CHOICES):
            return gettext('Invalid booking type.')
        hall_id = data.get('hall_id', party.hall_id if party else None)
        day = data.get('party_date', party.party_date if party else None)
        if kind == 'with_hall' and not hall_id:
            return gettext('Hall is required.')
        if hall_id and day:
            conflicts = PartyBooking.objects.filter(
                hall_id=hall_id, party_date=day, is_deleted=False,
            ).exclude(status='cancelled')
            if party:
                conflicts = conflicts.exclude(pk=party.pk)
            if conflicts.exists():
                return gettext('Hall is already reserved on that date.')
    if path.startswith('/api/upcoming-bookings/') and path.endswith(('/create/', '/update/')):
        match = re.search(r'/upcoming-bookings/(\d+)/', path)
        reservation = UpcomingBooking.objects.filter(pk=match[1]).first() if match else None
        if reservation and reservation.status not in ('pending', 'confirmed'):
            return gettext('Reservation is closed.')
        start = data.get('check_in_date', reservation.check_in_date if reservation else None)
        end = data.get('check_out_date', reservation.check_out_date if reservation else None)
        if not start or not end:
            return gettext('Both check-in and check-out dates are required.')
        start = date.fromisoformat(start) if isinstance(start, str) else start
        end = date.fromisoformat(end) if isinstance(end, str) else end
        if end <= start:
            return gettext('Check-out must be after check-in.')
        room_id = data.get('room_id', reservation.room_id if reservation else None)
        if room_id:
            conflicts = UpcomingBooking.objects.filter(
                room_id=room_id, status__in=['pending', 'confirmed'],
                check_in_date__lt=end,
            ).filter(models_Q(check_out_date__gt=start) | models_Q(check_out_date__isnull=True))
            if reservation:
                conflicts = conflicts.exclude(pk=reservation.pk)
            if conflicts.exists():
                return gettext('Room has an overlapping reservation.')
            room = Room.objects.get(pk=room_id)
            type_id = data.get('room_type_id')
            if type_id and room.room_type_id != int(type_id):
                return gettext('Room does not match the selected room type.')
        if data.get('status', 'pending') not in ('pending', 'confirmed', 'cancelled'):
            return gettext('Invalid reservation status.')
    if path == '/api/room-booking/create/':
        room_id = data.get('room_id')
        from django.utils import timezone
        if room_id and UpcomingBooking.objects.filter(
                room_id=room_id, status__in=['pending', 'confirmed'],
                check_in_date__lte=timezone.localdate(),
                check_out_date__gt=timezone.localdate()).exists():
            return gettext('Room is reserved today; check in through its reservation.')
    if path.startswith('/api/rooms/') and path.endswith(('/update/', '/delete/')):
        match = re.search(r'/rooms/(\d+)/', path)
        if match and RoomBooking.objects.filter(room_id=match[1], status='active').exists():
            return gettext('Cannot change or delete an occupied room.')
        if data.get('status') == 'booked':
            return gettext('Rooms become booked through check-in only.')
    if (data.get('status') and path.startswith('/api/order/')
            and data['status'] not in ('new', 'preparing', 'done', 'cancelled')):
        return gettext('Invalid order status.')
    if party and 'status' in data and data['status'] not in ('upcoming', 'ongoing', 'completed', 'cancelled'):
        return gettext('Invalid party status.')
    return None


def atomic_api(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        with transaction.atomic():
            response = view(request, *args, **kwargs)
            if response.status_code >= 400:
                transaction.set_rollback(True)
            return response
    return wrapped
