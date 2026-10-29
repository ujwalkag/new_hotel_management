# -*- coding: utf-8 -*-
"""
Views for the Hotel Management app.

Page views return rendered HTML.
API views (prefixed api_) return JsonResponse and are csrf_exempt for
simplicity in a local desktop app.
"""
import json
from decimal import Decimal, InvalidOperation
from datetime import date, timedelta

from django.shortcuts import render, get_object_or_404, redirect
from django.utils.translation import gettext
from django.http import JsonResponse, Http404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET
from django.utils import timezone
from django.utils.translation import activate
from django.db.models import Sum, Q, Count
from django.core.exceptions import ValidationError

from .models import (
    MenuCategory, MenuItem, GSTRate,
    Bill, BillItem,
    Order, OrderItem,
    HotelSettings,
    RoomType, Room, RoomBooking, RoomFoodOrder,
    UpcomingBooking,
    PartyHall, PartyAccessory, PartyBooking,
    PartyMenuItem, PartyAccessoryBooking,
)
from .context_processors import language_for_request


# ═══════════════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def _json_body(request):
    """Use the validated payload for API requests."""
    if hasattr(request, 'api_data'):
        return request.api_data
    try:
        return json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        return {}


def _lang(request):
    """Return current language code from session / Django."""
    return language_for_request(request)


def _room_type_data(room_type, lang):
    return {
        'id': room_type.id, 'name_en': room_type.name_en, 'name_hi': room_type.name_hi,
        'name': room_type.get_name(lang), 'room_category': room_type.room_category,
        'room_category_display': room_type.get_room_category_display(),
        'price_per_night': str(room_type.price_per_night),
        'description_en': room_type.description_en, 'description_hi': room_type.description_hi,
        'is_active': room_type.is_active,
    }


def _line_total(price, quantity):
    total = price * quantity
    if not total.is_finite() or not Decimal('0') <= total <= Decimal('9999999999.99'):
        raise ValidationError(gettext('Line total is outside the supported billing range.'))
    return total


# ═══════════════════════════════════════════════════════════════════════════
# PAGE VIEWS
# ═══════════════════════════════════════════════════════════════════════════

def dashboard_view(request):
    """Main dashboard — today's summary stats."""
    today = timezone.localdate()

    bills_today = Bill.objects.filter(
        created_at__date=today, is_deleted=False
    )
    total_bills = bills_today.count()
    total_revenue = bills_today.aggregate(s=Sum('total'))['s'] or Decimal('0.00')

    pending_orders = Order.objects.filter(
        status__in=['new', 'preparing']
    ).count()

    recent_bills = Bill.objects.filter(is_deleted=False)[:5]
    recent_orders = Order.objects.exclude(status='cancelled')[:5]

    # ── Room stats ──
    total_rooms = Room.objects.filter(is_active=True).count()
    available_rooms = Room.objects.filter(is_active=True, status='available').count()
    booked_rooms = Room.objects.filter(is_active=True, status='booked').count()

    # ── Upcoming bookings (next 7 days) ──
    upcoming_start = today
    upcoming_end = today + timedelta(days=7)
    upcoming_bookings = UpcomingBooking.objects.filter(
        check_in_date__gte=upcoming_start,
        check_in_date__lte=upcoming_end,
        status__in=['pending', 'confirmed'],
    )[:10]

    # ── Upcoming parties (next 7 days) ──
    upcoming_parties = PartyBooking.objects.filter(
        party_date__gte=today,
        party_date__lte=today + timedelta(days=7),
        status__in=['upcoming', 'ongoing'],
        is_deleted=False
    ).select_related('hall')[:5]

    return render(request, 'dashboard.html', {
        'total_bills': total_bills,
        'total_revenue': total_revenue,
        'pending_orders': pending_orders,
        'recent_bills': recent_bills,
        'recent_orders': recent_orders,
        'total_rooms': total_rooms,
        'available_rooms': available_rooms,
        'booked_rooms': booked_rooms,
        'upcoming_bookings': upcoming_bookings,
        'today': today,
        'upcoming_parties': upcoming_parties,
    })


# ── Billing pages ─────────────────────────────────────────────────────────

def manual_bill_view(request):
    """Page for creating a manual bill (select items → generate)."""
    categories = MenuCategory.objects.filter(is_active=True).prefetch_related('items')
    gst_rates = GSTRate.objects.filter(is_active=True)
    return render(request, 'billing/manual_bill.html', {
        'categories': categories,
        'gst_rates': gst_rates,
    })


def bill_history_view(request):
    """List past bills with filters."""
    bills = Bill.objects.filter(is_deleted=False)

    # Date filter
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    search = request.GET.get('search', '')

    if date_from:
        bills = bills.filter(created_at__date__gte=date_from)
    if date_to:
        bills = bills.filter(created_at__date__lte=date_to)
    if search:
        bills = bills.filter(
            Q(bill_number__icontains=search) |
            Q(customer_name__icontains=search) |
            Q(customer_phone__icontains=search)
        )

    return render(request, 'billing/bill_history.html', {
        'bills': bills[:100],
        'date_from': date_from,
        'date_to': date_to,
        'search': search,
    })


def bill_detail_view(request, bill_id):
    """Show bill detail."""
    bill = get_object_or_404(Bill, pk=bill_id, is_deleted=False)
    return render(request, 'billing/bill_detail.html', {
        'bill': bill,
        'items': bill.items.all(),
    })


def bill_edit_view(request, bill_id):
    """Edit an existing bill."""
    bill = get_object_or_404(Bill, pk=bill_id, is_deleted=False)
    categories = MenuCategory.objects.filter(is_active=True).prefetch_related('items')
    gst_rates = GSTRate.objects.filter(is_active=True)
    return render(request, 'billing/bill_edit.html', {
        'bill': bill,
        'bill_items': bill.items.all(),
        'categories': categories,
        'gst_rates': gst_rates,
    })


def bill_delete_view(request, bill_id):
    """Soft-delete a bill."""
    bill = get_object_or_404(Bill, pk=bill_id)
    if request.method == 'POST':
        bill.is_deleted = True
        bill.save(update_fields=['is_deleted'])
        return redirect('core:bill_history')
    return render(request, 'billing/bill_delete_confirm.html', {
        'bill': bill,
    })


def bill_receipt_view(request, bill_id):
    """Render receipt for thermal printing (minimal CSS, 80mm width)."""
    bill = get_object_or_404(Bill, pk=bill_id, is_deleted=False)
    lang = bill.language or 'en'
    response = render(request, 'billing/bill_receipt.html', {
        'bill': bill,
        'items': bill.items.all(),
        'lang': lang,
        'hotel_name': HotelSettings.get('hotel_name', 'Hotel Restaurant'),
        'hotel_name_hi': HotelSettings.get('hotel_name_hi', ''),
        'hotel_address': HotelSettings.get('hotel_address', ''),
        'hotel_phone': HotelSettings.get('hotel_phone', ''),
        'hotel_gstin': HotelSettings.get('hotel_gstin', ''),
    })
    response.headers['Content-Language'] = lang
    return response


# ── Kitchen / Order pages ─────────────────────────────────────────────────

def kitchen_display_view(request):
    """Full-screen kitchen display (auto-polls for new orders)."""
    return render(request, 'kitchen/display.html')


def order_app_view(request):
    """Mobile-friendly order-taking page."""
    categories = MenuCategory.objects.filter(is_active=True).prefetch_related('items')
    return render(request, 'kitchen/order_app.html', {
        'categories': categories,
    })


# ── Management pages ──────────────────────────────────────────────────────

def menu_manage_view(request):
    """CRUD for menu categories and items."""
    categories = MenuCategory.objects.all().prefetch_related('items')
    return render(request, 'manage/menu_manage.html', {
        'categories': categories,
    })


def gst_manage_view(request):
    """CRUD for GST rates."""
    gst_rates = GSTRate.objects.all()
    return render(request, 'manage/gst_manage.html', {
        'gst_rates': gst_rates,
    })


def settings_view(request):
    """Hotel settings page."""
    keys = ['hotel_name', 'hotel_name_hi', 'hotel_address', 'hotel_phone', 'hotel_gstin']
    settings_data = {k: HotelSettings.get(k, '') for k in keys}
    return render(request, 'manage/settings.html', {
        'settings_data': settings_data,
    })


# ═══════════════════════════════════════════════════════════════════════════
# API — MENU
# ═══════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_menu(request):
    """GET: Return menu items as JSON with optional filters."""
    lang = _lang(request)
    items = MenuItem.objects.select_related('category')

    # Filters
    category_id = request.GET.get('category')
    search = request.GET.get('search', '')
    veg = request.GET.get('veg')

    if category_id:
        items = items.filter(category_id=category_id)
    if search:
        items = items.filter(
            Q(name_en__icontains=search) |
            Q(name_hi__icontains=search)
        )
    if veg is not None and veg != '':
        items = items.filter(is_veg=(veg in ('1', 'true', 'True')))

    data = []
    for item in items:
        data.append({
            'id': item.id,
            'name_en': item.name_en,
            'name_hi': item.name_hi,
            'name': item.get_name(lang),
            'price': str(item.price),
            'is_veg': item.is_veg,
            'is_available': item.is_available,
            'is_orderable': item.is_available and item.category.is_active,
            'display_order': item.display_order,
            'description_en': item.description_en,
            'description_hi': item.description_hi,
            'category_id': item.category_id,
            'category_name': item.category.get_name(lang),
            'description': item.get_description(lang),
        })

    return JsonResponse({
        'success': True, 'items': data,
        'categories': list(MenuCategory.objects.values('id', 'name_en', 'name_hi', 'is_active', 'display_order')),
    })


# ═══════════════════════════════════════════════════════════════════════════
# API — BILLING
# ═══════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_create_bill(request):
    """
    POST: Create a bill from JSON payload.
    {
        customer_name, customer_phone, notes,
        items: [{menu_item_id, quantity, price}],
        gst_rate_id,
        language
    }
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    data = _json_body(request)
    items_data = data.get('items', [])
    if not items_data:
        return JsonResponse({'success': False, 'error': gettext('No items provided')}, status=400)

    # GST rate
    gst_rate = None
    gst_rate_id = data.get('gst_rate_id')
    if gst_rate_id:
        try:
            gst_rate = GSTRate.objects.get(pk=gst_rate_id, is_active=True)
        except GSTRate.DoesNotExist:
            pass

    # Calculate totals
    subtotal = Decimal('0.00')
    bill_items = []
    for item_data in items_data:
        menu_item = None
        menu_item_id = item_data.get('menu_item_id')
        if menu_item_id:
            try:
                menu_item = MenuItem.objects.get(pk=menu_item_id)
            except MenuItem.DoesNotExist:
                pass

        qty = int(item_data.get('quantity', 1))
        try:
            price = Decimal(str(item_data.get('price', 0)))
        except (InvalidOperation, TypeError):
            price = Decimal('0.00')

        line_total = _line_total(price, qty)
        subtotal += line_total

        bill_items.append({
            'menu_item': menu_item,
            'item_name_en': menu_item.name_en if menu_item else item_data.get('item_name_en', gettext('Item')),
            'item_name_hi': menu_item.name_hi if menu_item else item_data.get('item_name_hi', ''),
            'quantity': qty,
            'price': price,
            'total': line_total,
        })

    gst_amount = Decimal('0.00')
    if gst_rate:
        gst_amount = (subtotal * gst_rate.percentage / Decimal('100')).quantize(Decimal('0.01'))
    total = subtotal + gst_amount

    bill = Bill.objects.create(
        bill_number=Bill.generate_bill_number(),
        customer_name=data.get('customer_name', ''),
        customer_phone=data.get('customer_phone', ''),
        notes=data.get('notes', ''),
        subtotal=subtotal,
        gst_rate=gst_rate,
        gst_amount=gst_amount,
        total=total,
        bill_type='manual',
        language=data.get('language', _lang(request)),
    )

    for bi in bill_items:
        BillItem.objects.create(bill=bill, **bi)

    return JsonResponse({
        'success': True,
        'bill_id': bill.id,
        'bill_number': bill.bill_number,
        'total': str(bill.total),
    })


@csrf_exempt
def api_update_bill(request, bill_id):
    """POST: Update an existing bill."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    bill = get_object_or_404(Bill, pk=bill_id, is_deleted=False)
    if bill.bill_type != 'manual':
        return JsonResponse({'success': False, 'error': gettext('Linked bills are immutable; edit the source before billing.')}, status=409)
    data = _json_body(request)

    # Update header fields
    bill.customer_name = data.get('customer_name', bill.customer_name)
    bill.customer_phone = data.get('customer_phone', bill.customer_phone)
    bill.notes = data.get('notes', bill.notes)
    bill.language = data.get('language', bill.language)

    # GST rate
    gst_rate_id = data.get('gst_rate_id')
    if gst_rate_id:
        try:
            bill.gst_rate = GSTRate.objects.get(pk=gst_rate_id, is_active=True)
        except GSTRate.DoesNotExist:
            bill.gst_rate = None
    elif 'gst_rate_id' in data:
        bill.gst_rate = None

    # Replace items if provided
    items_data = data.get('items')
    if items_data is not None:
        bill.items.all().delete()
        subtotal = Decimal('0.00')
        for item_data in items_data:
            menu_item = None
            menu_item_id = item_data.get('menu_item_id')
            if menu_item_id:
                try:
                    menu_item = MenuItem.objects.get(pk=menu_item_id)
                except MenuItem.DoesNotExist:
                    pass

            qty = int(item_data.get('quantity', 1))
            try:
                price = Decimal(str(item_data.get('price', 0)))
            except (InvalidOperation, TypeError):
                price = Decimal('0.00')

            line_total = _line_total(price, qty)
            subtotal += line_total

            BillItem.objects.create(
                bill=bill,
                menu_item=menu_item,
                item_name_en=menu_item.name_en if menu_item else item_data.get('item_name_en', gettext('Item')),
                item_name_hi=menu_item.name_hi if menu_item else item_data.get('item_name_hi', ''),
                quantity=qty,
                price=price,
                total=line_total,
            )

        bill.subtotal = subtotal

    bill.gst_amount = Decimal('0.00')
    bill.gst_percentage = bill.gst_rate.percentage if bill.gst_rate else 0
    if bill.gst_rate:
        bill.gst_amount = (bill.subtotal * bill.gst_rate.percentage / Decimal('100')).quantize(Decimal('0.01'))
    bill.total = bill.subtotal + bill.gst_amount

    bill.save()

    return JsonResponse({
        'success': True,
        'bill_id': bill.id,
        'bill_number': bill.bill_number,
        'total': str(bill.total),
    })


# ═══════════════════════════════════════════════════════════════════════════
# API — ORDERS
# ═══════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_orders(request):
    """GET: Return current active orders for kitchen display."""
    orders = Order.objects.filter(
        status__in=['new', 'preparing']
    ).prefetch_related('items')

    data = []
    for order in orders:
        items = []
        for oi in order.items.all():
            items.append({
                'id': oi.id,
                'name_en': oi.item_name_en,
                'name_hi': oi.item_name_hi,
                'item_name_en': oi.item_name_en,
                'item_name_hi': oi.item_name_hi,
                'quantity': oi.quantity,
                'notes': oi.notes,
                'status': oi.status,
            })
        data.append({
            'id': order.id,
            'order_number': order.order_number,
            'table_number': order.table_number,
            'customer_name': order.customer_name,
            'status': order.status,
            'notes': order.notes,
            'created_at': order.created_at.isoformat(),
            'items': items,
        })

    return JsonResponse({'success': True, 'orders': data})


@csrf_exempt
def api_create_order(request):
    """
    POST: Create a new order.
    {
        table_number, customer_name, notes,
        items: [{menu_item_id, quantity, notes}]
    }
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    data = _json_body(request)
    items_data = data.get('items', [])
    if not items_data:
        return JsonResponse({'success': False, 'error': gettext('No items provided')}, status=400)

    order = Order.objects.create(
        order_number=Order.generate_order_number(),
        table_number=data.get('table_number', ''),
        customer_name=data.get('customer_name', ''),
        notes=data.get('notes', ''),
        status='new',
    )

    for item_data in items_data:
        menu_item = None
        menu_item_id = item_data.get('menu_item_id')
        if menu_item_id:
            try:
                menu_item = MenuItem.objects.get(pk=menu_item_id)
            except MenuItem.DoesNotExist:
                continue

        OrderItem.objects.create(
            order=order,
            menu_item=menu_item,
            item_name_en=menu_item.name_en if menu_item else 'Unknown',
            item_name_hi=menu_item.name_hi if menu_item else '',
            quantity=int(item_data.get('quantity', 1)),
            price=menu_item.price if menu_item else Decimal('0.00'),
            notes=item_data.get('notes', ''),
            status='pending',
        )

    return JsonResponse({
        'success': True,
        'order_id': order.id,
        'order_number': order.order_number,
    })


@csrf_exempt
def api_update_order(request, order_id):
    """POST: Update order status."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    order = get_object_or_404(Order, pk=order_id)
    data = _json_body(request)
    if data.get('status') == 'done':
        return api_mark_order_done(request, order_id)
    if order.status in ('done', 'billed', 'cancelled'):
        return JsonResponse({'success': False, 'error': gettext('Order is closed')}, status=409)

    new_status = data.get('status')
    if new_status and new_status in dict(Order.STATUS_CHOICES):
        order.status = new_status
        order.save(update_fields=['status', 'updated_at'])

    # Optionally update item statuses
    item_updates = data.get('item_updates', [])
    for iu in item_updates:
        try:
            oi = OrderItem.objects.get(pk=iu['id'], order=order)
            if iu.get('status') in dict(OrderItem.STATUS_CHOICES):
                oi.status = iu['status']
                oi.save(update_fields=['status'])
        except (OrderItem.DoesNotExist, KeyError):
            pass

    return JsonResponse({'success': True, 'order_id': order.id, 'status': order.status})


@csrf_exempt
def api_order_items(request, order_id):
    """POST: Add / update / delete items on an existing order."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    order = get_object_or_404(Order, pk=order_id)
    if order.status in ('done', 'billed', 'cancelled'):
        return JsonResponse({'success': False, 'error': gettext('Order is closed')}, status=409)
    data = _json_body(request)
    action = data.get('action', 'add')  # add | update | delete

    if action == 'add':
        items_data = data.get('items', [])
        added = []
        for item_data in items_data:
            menu_item = None
            menu_item_id = item_data.get('menu_item_id')
            if menu_item_id:
                try:
                    menu_item = MenuItem.objects.get(pk=menu_item_id)
                except MenuItem.DoesNotExist:
                    continue
            oi = OrderItem.objects.create(
                order=order,
                menu_item=menu_item,
                item_name_en=menu_item.name_en if menu_item else 'Unknown',
                item_name_hi=menu_item.name_hi if menu_item else '',
                quantity=int(item_data.get('quantity', 1)),
                price=menu_item.price if menu_item else Decimal('0.00'),
                notes=item_data.get('notes', ''),
                status='pending',
            )
            added.append(oi.id)
        return JsonResponse({'success': True, 'added': added})

    elif action == 'update':
        item_id = data.get('item_id')
        try:
            oi = OrderItem.objects.get(pk=item_id, order=order)
            if 'quantity' in data:
                oi.quantity = int(data['quantity'])
            if 'notes' in data:
                oi.notes = data['notes']
            if 'status' in data and data['status'] in dict(OrderItem.STATUS_CHOICES):
                oi.status = data['status']
            oi.save()
            return JsonResponse({'success': True, 'item_id': oi.id})
        except OrderItem.DoesNotExist:
            return JsonResponse({'success': False, 'error': gettext('Item not found')}, status=404)

    elif action == 'delete':
        item_id = data.get('item_id')
        deleted = OrderItem.objects.filter(pk=item_id, order=order).delete()
        return JsonResponse({'success': True, 'deleted': deleted[0]})

    return JsonResponse({'success': False, 'error': gettext('Invalid action')}, status=400)


@csrf_exempt
def api_mark_order_done(request, order_id):
    """POST: Mark order done and auto-create a bill from its items."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    order = get_object_or_404(Order, pk=order_id)
    existing_bill = Bill.objects.filter(order=order).first()
    if existing_bill:
        return JsonResponse({
            'success': True, 'order_id': order.id, 'bill_id': existing_bill.id,
            'bill_number': existing_bill.bill_number, 'total': str(existing_bill.total),
        })
    if order.status == 'cancelled' or not order.items.exists():
        return JsonResponse({'success': False, 'error': gettext('Cannot bill a cancelled or empty order')}, status=400)
    data = _json_body(request)

    # Update order status
    order.status = 'done'
    order.save(update_fields=['status', 'updated_at'])

    # Auto-create bill
    gst_rate = None
    gst_rate_id = data.get('gst_rate_id')
    if gst_rate_id:
        try:
            gst_rate = GSTRate.objects.get(pk=gst_rate_id, is_active=True)
        except GSTRate.DoesNotExist:
            pass

    subtotal = Decimal('0.00')
    bill_items = []
    for oi in order.items.all():
        line_total = _line_total(oi.price, oi.quantity)
        subtotal += line_total
        bill_items.append({
            'menu_item': oi.menu_item,
            'item_name_en': oi.item_name_en,
            'item_name_hi': oi.item_name_hi,
            'quantity': oi.quantity,
            'price': oi.price,
            'total': line_total,
        })

    gst_amount = Decimal('0.00')
    if gst_rate:
        gst_amount = (subtotal * gst_rate.percentage / Decimal('100')).quantize(Decimal('0.01'))
    total = subtotal + gst_amount

    bill = Bill.objects.create(
        bill_number=Bill.generate_bill_number(),
        customer_name=order.customer_name,
        subtotal=subtotal,
        gst_rate=gst_rate,
        gst_amount=gst_amount,
        total=total,
        bill_type='order',
        language=data.get('language', _lang(request)),
        order=order,
    )

    for bi in bill_items:
        BillItem.objects.create(bill=bill, **bi)

    order.status = 'billed'
    order.save(update_fields=['status', 'updated_at'])

    return JsonResponse({
        'success': True,
        'order_id': order.id,
        'bill_id': bill.id,
        'bill_number': bill.bill_number,
        'total': str(bill.total),
    })


# ═══════════════════════════════════════════════════════════════════════════
# API — GST
# ═══════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_gst(request):
    """GET: list GST rates.  POST: create a new GST rate."""
    if request.method == 'GET':
        rates = GSTRate.objects.all()
        data = [
            {
                'id': r.id,
                'name': r.name,
                'percentage': str(r.percentage),
                'is_active': r.is_active,
            }
            for r in rates
        ]
        return JsonResponse({'success': True, 'rates': data})

    if request.method == 'POST':
        body = _json_body(request)
        name = body.get('name', '').strip()
        try:
            percentage = Decimal(str(body.get('percentage', 0)))
        except (InvalidOperation, TypeError):
            return JsonResponse({'success': False, 'error': gettext('Invalid percentage')}, status=400)

        if not name:
            return JsonResponse({'success': False, 'error': gettext('Name is required')}, status=400)

        rate = GSTRate.objects.create(
            name=name,
            percentage=percentage,
            is_active=body.get('is_active', True),
        )
        return JsonResponse({'success': True, 'id': rate.id, 'name': rate.name})

    return JsonResponse({'success': False, 'error': gettext('Method not allowed')}, status=405)


@csrf_exempt
def api_gst_update(request, gst_id):
    """POST: Update a GST rate."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    rate = get_object_or_404(GSTRate, pk=gst_id)
    body = _json_body(request)

    if 'name' in body:
        rate.name = body['name'].strip()
    if 'percentage' in body:
        try:
            rate.percentage = Decimal(str(body['percentage']))
        except (InvalidOperation, TypeError):
            pass
    if 'is_active' in body:
        rate.is_active = bool(body['is_active'])
    rate.save()

    return JsonResponse({'success': True, 'id': rate.id})


@csrf_exempt
def api_gst_delete(request, gst_id):
    """POST: Delete a GST rate."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    rate = get_object_or_404(GSTRate, pk=gst_id)
    rate.delete()
    return JsonResponse({'success': True})


# ═══════════════════════════════════════════════════════════════════════════
# API — MENU MANAGEMENT
# ═══════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_menu_category(request, cat_id=None):
    """POST: Create or update a menu category."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    body = _json_body(request)
    if cat_id is not None:
        category = get_object_or_404(MenuCategory, pk=cat_id)
        body = {
            'name_en': category.name_en, 'name_hi': category.name_hi,
            'display_order': category.display_order, 'is_active': category.is_active,
            **body, 'id': category.id,
        }
    cat_id = body.get('id')
    name_en = body.get('name_en', '').strip()
    name_hi = body.get('name_hi', '').strip()
    display_order = int(body.get('display_order', 0))
    is_active = body.get('is_active', True)

    if not name_en:
        return JsonResponse({'success': False, 'error': gettext('name_en is required')}, status=400)

    if cat_id:
        cat = get_object_or_404(MenuCategory, pk=cat_id)
        cat.name_en = name_en
        cat.name_hi = name_hi
        cat.display_order = display_order
        cat.is_active = is_active
        cat.save()
    else:
        cat = MenuCategory.objects.create(
            name_en=name_en,
            name_hi=name_hi,
            display_order=display_order,
            is_active=is_active,
        )

    return JsonResponse({'success': True, 'id': cat.id, 'name_en': cat.name_en})


@csrf_exempt
def api_menu_item(request, item_id=None):
    """POST: Create or update a menu item."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    body = _json_body(request)
    if item_id is not None:
        item = get_object_or_404(MenuItem, pk=item_id)
        fields = ['name_en', 'name_hi', 'price', 'is_veg', 'is_available',
                  'description_en', 'description_hi', 'display_order', 'category_id']
        body = {**{field: getattr(item, field) for field in fields}, **body, 'id': item.id}
    item_id = body.get('id')
    category_id = body.get('category_id')
    name_en = body.get('name_en', '').strip()

    if not name_en:
        return JsonResponse({'success': False, 'error': gettext('name_en is required')}, status=400)
    if not category_id:
        return JsonResponse({'success': False, 'error': gettext('category_id is required')}, status=400)

    cat = get_object_or_404(MenuCategory, pk=category_id)

    try:
        price = Decimal(str(body.get('price', 0)))
    except (InvalidOperation, TypeError):
        price = Decimal('0.00')

    defaults = {
        'category': cat,
        'name_en': name_en,
        'name_hi': body.get('name_hi', '').strip(),
        'price': price,
        'is_veg': body.get('is_veg', True),
        'is_available': body.get('is_available', True),
        'description_en': body.get('description_en', '').strip(),
        'description_hi': body.get('description_hi', '').strip(),
        'display_order': int(body.get('display_order', 0)),
    }

    if item_id:
        item = get_object_or_404(MenuItem, pk=item_id)
        for k, v in defaults.items():
            setattr(item, k, v)
        item.save()
    else:
        item = MenuItem.objects.create(**defaults)

    return JsonResponse({'success': True, 'id': item.id, 'name_en': item.name_en})


@csrf_exempt
def api_menu_item_delete(request, item_id):
    """POST: Delete a menu item."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    item = get_object_or_404(MenuItem, pk=item_id)
    item.delete()
    return JsonResponse({'success': True})


@csrf_exempt
def api_menu_category_delete(request, cat_id):
    """POST: Delete an empty menu category."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    cat = get_object_or_404(MenuCategory, pk=cat_id)
    if cat.items.exists():
        return JsonResponse({'success': False, 'error': gettext('Move or delete the category items first.')}, status=400)
    cat.delete()
    return JsonResponse({'success': True})


# ═══════════════════════════════════════════════════════════════════════════
# API — LANGUAGE / SETTINGS
# ═══════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_set_language(request):
    """POST: Switch UI language (en / hi)."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    body = _json_body(request)
    lang = body.get('language', _lang(request))
    if lang not in ('en', 'hi'):
        lang = 'en'

    # Activate for this request
    activate(lang)

    # Persist in session
    request.session['django_language'] = lang
    request.session['app_language'] = lang
    request.session['_language'] = lang

    response = JsonResponse({'success': True, 'language': lang})
    response.set_cookie('django_language', lang, max_age=31536000, samesite='Lax')
    return response


@csrf_exempt
def api_settings_update(request):
    """POST: Update hotel settings."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    body = _json_body(request)
    allowed_keys = ['hotel_name', 'hotel_name_hi', 'hotel_address', 'hotel_phone', 'hotel_gstin', 'default_language']
    updated = []

    for key in allowed_keys:
        if key in body:
            HotelSettings.set(key, str(body[key]).strip())
            updated.append(key)

    return JsonResponse({'success': True, 'updated': updated})


# ═══════════════════════════════════════════════════════════════════════════════
# AUTH VIEWS
# ═══════════════════════════════════════════════════════════════════════════════

import hashlib

def _hash_pin(pin):
    """Simple hash for PIN storage."""
    return hashlib.sha256(f"hotel-pin-{pin}".encode()).hexdigest()


def _get_admin_pin_hash():
    stored = HotelSettings.get('admin_pin_hash', '')
    if not stored:
        # Default admin PIN: 1234
        default_hash = _hash_pin('1234')
        HotelSettings.set('admin_pin_hash', default_hash)
        return default_hash
    return stored


def _get_staff_pin_hash():
    stored = HotelSettings.get('staff_pin_hash', '')
    if not stored:
        # Default staff PIN: 0000
        default_hash = _hash_pin('0000')
        HotelSettings.set('staff_pin_hash', default_hash)
        return default_hash
    return stored


@csrf_exempt
def login_view(request):
    """PIN-based login page."""
    if request.method == 'GET':
        if request.session.get('is_authenticated'):
            return redirect('/')
        return render(request, 'login.html', {})
    
    # POST — validate PIN
    pin = request.POST.get('pin', '').strip()
    if len(pin) != 4 or not pin.isdigit():
        return render(request, 'login.html', {'error': gettext('Invalid PIN')})
    
    pin_hash = _hash_pin(pin)
    
    if pin_hash == _get_admin_pin_hash():
        request.session['is_authenticated'] = True
        request.session['is_admin'] = True
        request.session['user_role'] = 'admin'
        return redirect('/')
    elif pin_hash == _get_staff_pin_hash():
        request.session['is_authenticated'] = True
        request.session['is_admin'] = False
        request.session['user_role'] = 'staff'
        return redirect('/')
    else:
        return render(request, 'login.html', {'error': gettext('Wrong PIN')})


def logout_view(request):
    """Clear session and redirect to login."""
    request.session.flush()
    return redirect('/auth/login/')


@csrf_exempt
def change_pin_view(request):
    """Admin-only PIN change (both admin and staff PINs)."""
    if request.method == 'GET':
        return render(request, 'manage/settings.html')
    
    body = _json_body(request)
    pin_type = body.get('pin_type', '')  # 'admin' or 'staff'
    new_pin = body.get('new_pin', '').strip()
    
    if len(new_pin) != 4 or not new_pin.isdigit():
        return JsonResponse({'success': False, 'error': gettext('PIN must be exactly 4 digits')})
    
    if pin_type == 'admin':
        HotelSettings.set('admin_pin_hash', _hash_pin(new_pin))
    elif pin_type == 'staff':
        HotelSettings.set('staff_pin_hash', _hash_pin(new_pin))
    else:
        return JsonResponse({'success': False, 'error': gettext('Invalid pin_type')})
    
    return JsonResponse({
        'success': True,
        'message': gettext('%(role)s PIN updated.') % {'role': gettext(pin_type.title())},
    })


# ═══════════════════════════════════════════════════════════════════════════════
# ROOM MANAGEMENT — PAGE VIEWS
# ═══════════════════════════════════════════════════════════════════════════════

def rooms_dashboard_view(request):
    """Visual grid of all rooms with status colours."""
    lang = _lang(request)
    rooms = (
        Room.objects
        .filter(is_active=True)
        .select_related('room_type')
        .prefetch_related('bookings')
    )

    room_data = []
    for room in rooms:
        active_booking = room.bookings.filter(status='active').first()
        room_data.append({
            'id': room.id,
            'room_number': room.room_number,
            'floor': room.floor,
            'status': room.status,
            'room_type_name': room.room_type.get_name(lang),
            'room_category': room.room_type.get_room_category_display(),
            'price_per_night': str(room.room_type.price_per_night),
            'active_booking': {
                'id': active_booking.id,
                'booking_number': active_booking.booking_number,
                'guest_name': active_booking.guest_name,
                'check_in': active_booking.check_in.isoformat(),
            } if active_booking else None,
        })

    room_types = RoomType.objects.filter(is_active=True)
    return render(request, 'rooms/dashboard.html', {
        'rooms': room_data,
        'room_types': room_types,
    })


def room_types_view(request):
    """Admin page to manage room types."""
    room_types = RoomType.objects.all()
    return render(request, 'rooms/room_types.html', {
        'room_types': room_types,
    })


def room_booking_detail_view(request, booking_id):
    """Active booking detail — guest info, charges, food orders, checkout."""
    lang = _lang(request)
    booking = get_object_or_404(
        RoomBooking.objects.select_related('room', 'room__room_type', 'bill'),
        pk=booking_id,
    )
    food_orders = booking.food_orders.all().select_related('menu_item')
    categories = MenuCategory.objects.filter(is_active=True).prefetch_related('items')
    gst_rates = GSTRate.objects.filter(is_active=True)

    # Calculate totals
    nights = booking.get_nights()
    room_total = booking.get_room_total()
    food_total = sum(fo.total for fo in food_orders)
    grand_total = room_total + food_total

    return render(request, 'rooms/booking_detail.html', {
        'booking': booking,
        'food_orders': food_orders,
        'categories': categories,
        'gst_rates': gst_rates,
        'nights': nights,
        'room_total': room_total,
        'food_total': food_total,
        'grand_total': grand_total,
        'lang': lang,
    })


def upcoming_bookings_view(request):
    """List of future reservations."""
    upcoming = UpcomingBooking.objects.filter(
        status__in=['pending', 'confirmed'],
    ).select_related('room', 'room_type')
    room_types = RoomType.objects.filter(is_active=True)
    rooms = Room.objects.filter(is_active=True).select_related('room_type')
    return render(request, 'rooms/upcoming_bookings.html', {
        'upcoming_bookings': upcoming,
        'room_types': room_types,
        'rooms': rooms,
    })


# ═══════════════════════════════════════════════════════════════════════════════
# ROOM MANAGEMENT — API: ROOM TYPES
# ═══════════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_room_types(request):
    """GET: list room types.  POST: create a new room type."""
    if request.method == 'GET':
        lang = _lang(request)
        types = RoomType.objects.all()
        data = []
        for rt in types:
            data.append(_room_type_data(rt, lang))
        return JsonResponse({'success': True, 'room_types': data, 'types': data})

    if request.method == 'POST':
        body = _json_body(request)
        name_en = body.get('name_en', '').strip()
        if not name_en:
            return JsonResponse({'success': False, 'error': gettext('name_en is required')}, status=400)
        try:
            price = Decimal(str(body.get('price_per_night', 0)))
        except (InvalidOperation, TypeError):
            return JsonResponse({'success': False, 'error': gettext('Invalid price')}, status=400)

        rt = RoomType.objects.create(
            name_en=name_en,
            name_hi=body.get('name_hi', '').strip(),
            room_category=body.get('room_category', 'ac'),
            price_per_night=price,
            description_en=body.get('description_en', '').strip(),
            description_hi=body.get('description_hi', '').strip(),
            is_active=body.get('is_active', True),
        )
        return JsonResponse({'success': True, 'id': rt.id, 'name_en': rt.name_en})

    return JsonResponse({'success': False, 'error': gettext('Method not allowed')}, status=405)


@csrf_exempt
def api_room_type_update(request, type_id):
    """POST: Update a room type."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    rt = get_object_or_404(RoomType, pk=type_id)
    body = _json_body(request)

    if 'name_en' in body:
        rt.name_en = body['name_en'].strip()
    if 'name_hi' in body:
        rt.name_hi = body['name_hi'].strip()
    if 'room_category' in body:
        rt.room_category = body['room_category']
    if 'price_per_night' in body:
        try:
            rt.price_per_night = Decimal(str(body['price_per_night']))
        except (InvalidOperation, TypeError):
            pass
    if 'description_en' in body:
        rt.description_en = body['description_en'].strip()
    if 'description_hi' in body:
        rt.description_hi = body['description_hi'].strip()
    if 'is_active' in body:
        rt.is_active = bool(body['is_active'])
    rt.save()

    return JsonResponse({'success': True, 'id': rt.id})


@csrf_exempt
def api_room_type_delete(request, type_id):
    """POST: Delete a room type."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    rt = get_object_or_404(RoomType, pk=type_id)
    # Prevent deletion if rooms exist
    if rt.rooms.exists():
        return JsonResponse({
            'success': False,
            'error': gettext('Cannot delete: rooms of this type exist. Remove or reassign rooms first.'),
        }, status=400)
    rt.delete()
    return JsonResponse({'success': True})


# ═══════════════════════════════════════════════════════════════════════════════
# ROOM MANAGEMENT — API: ROOMS
# ═══════════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_rooms(request):
    """GET: List rooms with current status."""
    if request.method != 'GET':
        return JsonResponse({'success': False, 'error': gettext('GET required')}, status=405)
    lang = _lang(request)
    rooms = Room.objects.filter(is_active=True).select_related('room_type')
    data = []
    for r in rooms:
        active_booking = r.bookings.filter(status='active').first()
        data.append({
            'id': r.id,
            'room_number': r.room_number,
            'floor': r.floor,
            'status': r.status,
            'room_type_id': r.room_type_id,
            'room_type': _room_type_data(r.room_type, lang),
            'active_booking': {
                'id': active_booking.id, 'guest_name': active_booking.guest_name,
                'check_in': active_booking.check_in.isoformat(), 'nights': active_booking.get_nights(),
            } if active_booking else None,
            'room_type_name': r.room_type.get_name(lang),
            'room_category': r.room_type.room_category,
            'price_per_night': str(r.room_type.price_per_night),
            'active_booking_id': active_booking.id if active_booking else None,
            'guest_name': active_booking.guest_name if active_booking else '',
        })
    return JsonResponse({
        'success': True, 'rooms': data,
        'room_types': [_room_type_data(rt, lang) for rt in RoomType.objects.filter(is_active=True)],
    })


@csrf_exempt
def api_room_create(request):
    """POST: Create a new room."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    body = _json_body(request)
    room_number = body.get('room_number', '').strip()
    room_type_id = body.get('room_type_id')

    if not room_number:
        return JsonResponse({'success': False, 'error': gettext('room_number is required')}, status=400)
    if not room_type_id:
        return JsonResponse({'success': False, 'error': gettext('room_type_id is required')}, status=400)
    if Room.objects.filter(room_number=room_number).exists():
        return JsonResponse({'success': False, 'error': gettext('Room number already exists')}, status=400)

    rt = get_object_or_404(RoomType, pk=room_type_id)
    room = Room.objects.create(
        room_number=room_number,
        room_type=rt,
        floor=body.get('floor', '').strip(),
        status='available',
    )
    return JsonResponse({'success': True, 'id': room.id, 'room_number': room.room_number})


@csrf_exempt
def api_room_update(request, room_id):
    """POST: Update room details."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    room = get_object_or_404(Room, pk=room_id)
    body = _json_body(request)

    if 'room_number' in body:
        new_num = body['room_number'].strip()
        if new_num != room.room_number and Room.objects.filter(room_number=new_num).exists():
            return JsonResponse({'success': False, 'error': gettext('Room number already exists')}, status=400)
        room.room_number = new_num
    if 'room_type_id' in body:
        room.room_type = get_object_or_404(RoomType, pk=body['room_type_id'])
    if 'floor' in body:
        room.floor = body['floor'].strip()
    if 'status' in body and body['status'] in dict(Room.STATUS_CHOICES):
        room.status = body['status']
    if 'is_active' in body:
        room.is_active = bool(body['is_active'])
    room.save()

    return JsonResponse({'success': True, 'id': room.id})


@csrf_exempt
def api_room_delete(request, room_id):
    """POST: Soft-delete a room (set is_active=False)."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    room = get_object_or_404(Room, pk=room_id)
    # Prevent deletion if room has active booking
    if room.bookings.filter(status='active').exists():
        return JsonResponse({
            'success': False,
            'error': gettext('Cannot delete: room has an active booking.'),
        }, status=400)
    room.is_active = False
    room.save(update_fields=['is_active'])
    return JsonResponse({'success': True})


# ═══════════════════════════════════════════════════════════════════════════════
# ROOM MANAGEMENT — API: ROOM BOOKINGS
# ═══════════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_room_booking_create(request):
    """
    POST: Book a room (check-in).
    {
        room_id, guest_name, guest_aadhaar, guest_phone,
        guest_address, notes, has_gstin, gstin_number
    }
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    body = _json_body(request)
    room_id = body.get('room_id')
    guest_name = body.get('guest_name', '').strip()
    guest_aadhaar = body.get('guest_aadhaar', '').strip()
    guest_phone = body.get('guest_phone', '').strip()

    if not room_id:
        return JsonResponse({'success': False, 'error': gettext('room_id is required')}, status=400)
    if not guest_name:
        return JsonResponse({'success': False, 'error': gettext('guest_name is required')}, status=400)
    if not guest_aadhaar:
        return JsonResponse({'success': False, 'error': gettext('guest_aadhaar is required')}, status=400)
    if not guest_phone:
        return JsonResponse({'success': False, 'error': gettext('guest_phone is required')}, status=400)

    room = get_object_or_404(Room, pk=room_id, is_active=True)
    if room.status != 'available':
        return JsonResponse({'success': False, 'error': gettext('Room is not available')}, status=400)

    booking = RoomBooking.objects.create(
        booking_number=RoomBooking.generate_booking_number(),
        room=room,
        guest_name=guest_name,
        guest_aadhaar=guest_aadhaar,
        guest_phone=guest_phone,
        guest_address=body.get('guest_address', '').strip(),
        notes=body.get('notes', '').strip(),
        has_gstin=bool(body.get('has_gstin', False)),
        gstin_number=body.get('gstin_number', '').strip(),
        price_per_night=room.room_type.price_per_night,
        status='active',
    )

    # Mark room as booked
    room.status = 'booked'
    room.save(update_fields=['status'])

    return JsonResponse({
        'success': True,
        'booking_id': booking.id,
        'booking_number': booking.booking_number,
    })


@csrf_exempt
def api_room_booking_update(request, booking_id):
    """POST: Update guest info / GSTIN on an active booking."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    booking = get_object_or_404(RoomBooking, pk=booking_id)
    body = _json_body(request)

    if 'guest_name' in body:
        booking.guest_name = body['guest_name'].strip()
    if 'guest_aadhaar' in body:
        booking.guest_aadhaar = body['guest_aadhaar'].strip()
    if 'guest_phone' in body:
        booking.guest_phone = body['guest_phone'].strip()
    if 'guest_address' in body:
        booking.guest_address = body['guest_address'].strip()
    if 'notes' in body:
        booking.notes = body['notes'].strip()
    if 'has_gstin' in body:
        booking.has_gstin = bool(body['has_gstin'])
    if 'gstin_number' in body:
        booking.gstin_number = body['gstin_number'].strip()
    # Allow clearing GSTIN
    if body.get('has_gstin') is False:
        booking.gstin_number = ''

    booking.save()
    return JsonResponse({'success': True, 'booking_id': booking.id})


@csrf_exempt
def api_room_food_order(request, booking_id):
    """
    POST: Add a food item to a room booking.
    { menu_item_id, quantity, notes }
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    booking = get_object_or_404(RoomBooking, pk=booking_id, status='active')
    body = _json_body(request)
    menu_item_id = body.get('menu_item_id')

    if not menu_item_id:
        return JsonResponse({'success': False, 'error': gettext('menu_item_id is required')}, status=400)

    try:
        menu_item = MenuItem.objects.get(pk=menu_item_id)
    except MenuItem.DoesNotExist:
        return JsonResponse({'success': False, 'error': gettext('Menu item not found')}, status=404)

    qty = int(body.get('quantity', 1))
    if qty < 1:
        qty = 1
    line_total = _line_total(menu_item.price, qty)

    food_order = RoomFoodOrder.objects.create(
        booking=booking,
        menu_item=menu_item,
        item_name_en=menu_item.name_en,
        item_name_hi=menu_item.name_hi,
        quantity=qty,
        price=menu_item.price,
        total=line_total,
        notes=body.get('notes', '').strip(),
    )

    return JsonResponse({
        'success': True,
        'food_order_id': food_order.id,
        'item_name_en': food_order.item_name_en,
        'total': str(food_order.total),
    })


@csrf_exempt
def api_room_food_order_delete(request, booking_id, food_id):
    """POST: Remove a food order from a booking."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    food_order = get_object_or_404(RoomFoodOrder, pk=food_id, booking_id=booking_id)
    food_order.delete()
    return JsonResponse({'success': True})


@csrf_exempt
def api_room_checkout(request, booking_id):
    """
    POST: Checkout — generate bill and free the room.
    { gst_rate_id (optional), language }

    Steps:
    1. Calculate nights stayed
    2. Get room charges (price_per_night × nights)
    3. Get all food orders total
    4. Apply GST if applicable
    5. Create Bill (bill_type='room') + BillItems (room charge + food items)
    6. Link bill to booking
    7. Set booking.status='checked_out', booking.check_out=now
    8. Set room.status='available'
    9. Return bill_id
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    booking = get_object_or_404(
        RoomBooking.objects.select_related('room'),
        pk=booking_id,
    )
    if booking.bill_id:
        return JsonResponse({
            'success': True, 'bill_id': booking.bill_id,
            'bill_number': booking.bill.bill_number, 'total': str(booking.bill.total),
            'nights': booking.get_nights(),
        })
    if booking.status != 'active':
        return JsonResponse({'success': False, 'error': gettext('Stay is not active')}, status=409)
    body = _json_body(request)

    # 1 & 2: Room charges
    nights = booking.get_nights()
    room_charge = booking.price_per_night * nights

    # 3: Food charges
    food_orders = booking.food_orders.all()
    food_total = sum(fo.total for fo in food_orders)

    subtotal = room_charge + food_total

    # 4: GST
    gst_rate = None
    gst_rate_id = body.get('gst_rate_id')
    if gst_rate_id:
        try:
            gst_rate = GSTRate.objects.get(pk=gst_rate_id, is_active=True)
        except GSTRate.DoesNotExist:
            pass

    gst_amount = Decimal('0.00')
    if gst_rate:
        gst_amount = (subtotal * gst_rate.percentage / Decimal('100')).quantize(Decimal('0.01'))
    total = subtotal + gst_amount

    # 5: Create Bill
    lang = body.get('language', _lang(request))
    bill = Bill.objects.create(
        bill_number=Bill.generate_bill_number(),
        customer_name=booking.guest_name,
        customer_phone=booking.guest_phone,
        notes=f"Room {booking.room.room_number} | Booking #{booking.booking_number} | {nights} night(s)",
        subtotal=subtotal,
        gst_rate=gst_rate,
        gst_amount=gst_amount,
        total=total,
        bill_type='room',
        advance_paid=booking.advance_paid,
        language=lang,
    )

    # Room charge line item
    room_label_en = f"Room {booking.room.room_number} ({booking.room.room_type.name_en}) × {nights} night(s)"
    room_label_hi = f"कमरा {booking.room.room_number} ({booking.room.room_type.name_hi or booking.room.room_type.name_en}) × {nights} रात"
    BillItem.objects.create(
        bill=bill,
        menu_item=None,
        item_name_en=room_label_en,
        item_name_hi=room_label_hi,
        quantity=nights,
        price=booking.price_per_night,
        total=room_charge,
    )

    # Food item line items
    for fo in food_orders:
        BillItem.objects.create(
            bill=bill,
            menu_item=fo.menu_item,
            item_name_en=fo.item_name_en,
            item_name_hi=fo.item_name_hi,
            quantity=fo.quantity,
            price=fo.price,
            total=fo.total,
        )

    # 6: Link bill to booking
    booking.bill = bill

    # 7: Mark checked out
    booking.status = 'checked_out'
    booking.check_out = timezone.now()
    booking.save()

    # 8: Free the room
    room = booking.room
    room.status = 'available'
    room.save(update_fields=['status'])

    return JsonResponse({
        'success': True,
        'bill_id': bill.id,
        'bill_number': bill.bill_number,
        'total': str(bill.total),
        'nights': nights,
        'room_charge': str(room_charge),
        'food_total': str(food_total),
        'gst_amount': str(gst_amount),
    })


@csrf_exempt
def api_room_booking_cancel(request, booking_id):
    """POST: Cancel an active room booking and free the room."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    booking = get_object_or_404(RoomBooking, pk=booking_id, status='active')
    booking.status = 'cancelled'
    booking.check_out = timezone.now()
    booking.save()

    # Free the room
    room = booking.room
    room.status = 'available'
    room.save(update_fields=['status'])

    return JsonResponse({'success': True, 'booking_id': booking.id})


# ═══════════════════════════════════════════════════════════════════════════════
# ROOM MANAGEMENT — API: UPCOMING BOOKINGS
# ═══════════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_upcoming_bookings(request):
    """GET: List upcoming (future) bookings."""
    upcoming = UpcomingBooking.objects.filter(
        status__in=['pending', 'confirmed'],
    ).select_related('room', 'room_type')

    data = []
    for ub in upcoming:
        data.append({
            'id': ub.id,
            'guest_name': ub.guest_name,
            'guest_phone': ub.guest_phone,
            'room_id': ub.room_id,
            'room_number': ub.room.room_number if ub.room else '',
            'room_type_id': ub.room_type_id,
            'room_type_name': ub.room_type.name_en if ub.room_type else '',
            'check_in_date': ub.check_in_date.isoformat(),
            'check_out_date': ub.check_out_date.isoformat() if ub.check_out_date else '',
            'advance_paid': str(ub.advance_paid),
            'notes': ub.notes,
            'status': ub.status,
        })

    return JsonResponse({'success': True, 'upcoming_bookings': data})


@csrf_exempt
def api_upcoming_booking_create(request):
    """
    POST: Create an upcoming booking.
    {
        guest_name, guest_phone, room_id (opt), room_type_id (opt),
        check_in_date (YYYY-MM-DD), check_out_date (opt),
        advance_paid (opt), notes (opt)
    }
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    body = _json_body(request)
    guest_name = body.get('guest_name', '').strip()
    guest_phone = body.get('guest_phone', '').strip()
    check_in_date = body.get('check_in_date', '').strip()

    if not guest_name:
        return JsonResponse({'success': False, 'error': gettext('guest_name is required')}, status=400)
    if not guest_phone:
        return JsonResponse({'success': False, 'error': gettext('guest_phone is required')}, status=400)
    if not check_in_date:
        return JsonResponse({'success': False, 'error': gettext('check_in_date is required')}, status=400)

    try:
        ci_date = date.fromisoformat(check_in_date)
    except ValueError:
        return JsonResponse({'success': False, 'error': gettext('Invalid check_in_date format')}, status=400)

    co_date = None
    check_out_date = body.get('check_out_date', '').strip()
    if check_out_date:
        try:
            co_date = date.fromisoformat(check_out_date)
        except ValueError:
            pass

    room = None
    room_id = body.get('room_id')
    if room_id:
        try:
            room = Room.objects.get(pk=room_id, is_active=True)
        except Room.DoesNotExist:
            pass

    room_type = None
    room_type_id = body.get('room_type_id')
    if room_type_id:
        try:
            room_type = RoomType.objects.get(pk=room_type_id)
        except RoomType.DoesNotExist:
            pass

    try:
        advance = Decimal(str(body.get('advance_paid', 0)))
    except (InvalidOperation, TypeError):
        advance = Decimal('0.00')

    ub = UpcomingBooking.objects.create(
        guest_name=guest_name,
        guest_phone=guest_phone,
        room=room,
        room_type=room_type,
        check_in_date=ci_date,
        check_out_date=co_date,
        advance_paid=advance,
        notes=body.get('notes', '').strip(),
        status=body.get('status', 'pending'),
    )

    return JsonResponse({'success': True, 'id': ub.id})


@csrf_exempt
def api_upcoming_booking_update(request, ub_id):
    """POST: Update an upcoming booking."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    ub = get_object_or_404(UpcomingBooking, pk=ub_id)
    body = _json_body(request)

    if 'guest_name' in body:
        ub.guest_name = body['guest_name'].strip()
    if 'guest_phone' in body:
        ub.guest_phone = body['guest_phone'].strip()
    if 'room_id' in body:
        if body['room_id']:
            try:
                ub.room = Room.objects.get(pk=body['room_id'], is_active=True)
            except Room.DoesNotExist:
                pass
        else:
            ub.room = None
    if 'room_type_id' in body:
        if body['room_type_id']:
            try:
                ub.room_type = RoomType.objects.get(pk=body['room_type_id'])
            except RoomType.DoesNotExist:
                pass
        else:
            ub.room_type = None
    if 'check_in_date' in body:
        try:
            ub.check_in_date = date.fromisoformat(body['check_in_date'].strip())
        except ValueError:
            pass
    if 'check_out_date' in body:
        val = body['check_out_date'].strip() if body['check_out_date'] else ''
        if val:
            try:
                ub.check_out_date = date.fromisoformat(val)
            except ValueError:
                pass
        else:
            ub.check_out_date = None
    if 'advance_paid' in body:
        try:
            ub.advance_paid = Decimal(str(body['advance_paid']))
        except (InvalidOperation, TypeError):
            pass
    if 'notes' in body:
        ub.notes = body['notes'].strip()
    if 'status' in body and body['status'] in dict(UpcomingBooking.STATUS_CHOICES):
        ub.status = body['status']

    ub.save()
    return JsonResponse({'success': True, 'id': ub.id})


@csrf_exempt
def api_upcoming_booking_delete(request, ub_id):
    """POST: Delete an upcoming booking."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    ub = get_object_or_404(UpcomingBooking, pk=ub_id)
    ub.delete()
    return JsonResponse({'success': True})


@csrf_exempt
def api_upcoming_booking_mark_done(request, ub_id):
    """
    POST: Convert upcoming booking → active room booking.
    Requires: { room_id, guest_aadhaar }
    Optional: { guest_address, notes, has_gstin, gstin_number }
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    ub = get_object_or_404(UpcomingBooking, pk=ub_id)
    if ub.status not in ('pending', 'confirmed'):
        return JsonResponse({'success': False, 'error': gettext('Booking is not pending/confirmed')}, status=400)

    body = _json_body(request)
    room_id = body.get('room_id') or (ub.room_id if ub.room_id else None)
    guest_aadhaar = body.get('guest_aadhaar', '').strip()

    if not room_id:
        return JsonResponse({'success': False, 'error': gettext('room_id is required')}, status=400)
    if not guest_aadhaar:
        return JsonResponse({'success': False, 'error': gettext('guest_aadhaar is required')}, status=400)

    room = get_object_or_404(Room, pk=room_id, is_active=True)
    if room.status != 'available':
        return JsonResponse({'success': False, 'error': gettext('Room is not available')}, status=400)

    # Create active booking
    booking = RoomBooking.objects.create(
        booking_number=RoomBooking.generate_booking_number(),
        room=room,
        guest_name=ub.guest_name,
        advance_paid=ub.advance_paid,
        reservation=ub,
        guest_aadhaar=guest_aadhaar,
        guest_phone=ub.guest_phone,
        guest_address=body.get('guest_address', '').strip(),
        notes=body.get('notes', ub.notes).strip(),
        has_gstin=bool(body.get('has_gstin', False)),
        gstin_number=body.get('gstin_number', '').strip(),
        price_per_night=room.room_type.price_per_night,
        status='active',
    )

    # Mark room as booked
    room.status = 'booked'
    room.save(update_fields=['status'])

    # Mark upcoming booking as done
    ub.status = 'done'
    ub.save(update_fields=['status', 'updated_at'])

    return JsonResponse({
        'success': True,
        'booking_id': booking.id,
        'booking_number': booking.booking_number,
    })


# ═══════════════════════════════════════════════════════════════════════════════
# PARTY BOOKING — HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _recalculate_party_booking(booking):
    """Recalculate all totals for a party booking. Shared by all party APIs."""
    # Menu total
    menu_total = Decimal('0.00')
    for mi in booking.menu_items.all():
        menu_total += mi.total
    booking.menu_total = menu_total

    # Accessories total
    accessories_total = Decimal('0.00')
    for ab in booking.booked_accessories.all():
        accessories_total += ab.total
    booking.accessories_total = accessories_total

    # Subtotal = hall + menu + accessories + custom charges
    booking.subtotal = booking.hall_price + menu_total + accessories_total + booking.custom_charges

    # GST
    if booking.gst_rate:
        booking.gst_amount = (booking.subtotal * booking.gst_rate.percentage / Decimal('100')).quantize(Decimal('0.01'))
    else:
        booking.gst_amount = Decimal('0.00')

    booking.total = booking.subtotal + booking.gst_amount
    booking.full_clean()
    booking.save()
    return booking


# ═══════════════════════════════════════════════════════════════════════════════
# PARTY BOOKING — PAGE VIEWS
# ═══════════════════════════════════════════════════════════════════════════════

def party_list_view(request):
    """List all party bookings with filters."""
    bookings = PartyBooking.objects.filter(is_deleted=False).select_related('hall', 'gst_rate', 'bill')

    # Filters
    status = request.GET.get('status', '')
    booking_type = request.GET.get('type', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    search = request.GET.get('search', '')

    if status:
        bookings = bookings.filter(status=status)
    if booking_type:
        bookings = bookings.filter(booking_type=booking_type)
    if date_from:
        bookings = bookings.filter(party_date__gte=date_from)
    if date_to:
        bookings = bookings.filter(party_date__lte=date_to)
    if search:
        bookings = bookings.filter(
            Q(booking_number__icontains=search) |
            Q(customer_name__icontains=search) |
            Q(customer_phone__icontains=search)
        )

    return render(request, 'party/list.html', {
        'bookings': bookings[:100],
        'status': status,
        'booking_type': booking_type,
        'date_from': date_from,
        'date_to': date_to,
        'search': search,
        'status_choices': PartyBooking.STATUS_CHOICES,
        'type_choices': PartyBooking.BOOKING_TYPE_CHOICES,
    })


def party_create_view(request):
    """Multi-step party booking creation page."""
    categories = MenuCategory.objects.filter(is_active=True).prefetch_related('items')
    halls = PartyHall.objects.filter(is_active=True)
    accessories = PartyAccessory.objects.filter(is_active=True)
    gst_rates = GSTRate.objects.filter(is_active=True)
    return render(request, 'party/create.html', {
        'categories': categories,
        'halls': halls,
        'accessories': accessories,
        'gst_rates': gst_rates,
        'type_choices': PartyBooking.BOOKING_TYPE_CHOICES,
    })


def party_detail_view(request, booking_id):
    """Show party booking detail with all info."""
    booking = get_object_or_404(
        PartyBooking.objects.select_related('hall', 'gst_rate', 'bill'),
        pk=booking_id, is_deleted=False,
    )
    menu_items = booking.menu_items.all().select_related('menu_item')
    booked_accessories = booking.booked_accessories.all().select_related('accessory')
    categories = MenuCategory.objects.filter(is_active=True).prefetch_related('items')
    all_accessories = PartyAccessory.objects.filter(is_active=True)
    gst_rates = GSTRate.objects.filter(is_active=True)

    return render(request, 'party/detail.html', {
        'booking': booking,
        'menu_items': menu_items,
        'booked_accessories': booked_accessories,
        'categories': categories,
        'all_accessories': all_accessories,
        'gst_rates': gst_rates,
    })


def party_edit_view(request, booking_id):
    """Edit existing booking — customer info, date, members, notes."""
    booking = get_object_or_404(PartyBooking, pk=booking_id, is_deleted=False)
    halls = PartyHall.objects.filter(is_active=True)
    gst_rates = GSTRate.objects.filter(is_active=True)
    return render(request, 'party/edit.html', {
        'booking': booking,
        'halls': halls,
        'gst_rates': gst_rates,
        'type_choices': PartyBooking.BOOKING_TYPE_CHOICES,
    })


def party_halls_view(request):
    """Admin CRUD for party halls."""
    halls = PartyHall.objects.all()
    return render(request, 'party/halls.html', {
        'halls': halls,
    })


def party_accessories_view(request):
    """Admin CRUD for accessories."""
    accessories = PartyAccessory.objects.all()
    return render(request, 'party/accessories.html', {
        'accessories': accessories,
    })


# ═══════════════════════════════════════════════════════════════════════════════
# PARTY BOOKING — API: PARTY CRUD
# ═══════════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_party_create(request):
    """
    POST: Create a party booking.
    {
        booking_type, customer_name, customer_phone, customer_email,
        notes, party_date, party_time, members, event_type,
        hall_id (if with_hall), advance_paid,
        menu_items: [{menu_item_id, quantity}],
        accessories: [{accessory_id, quantity}],
        custom_charges (if custom), custom_charges_note,
        gst_rate_id
    }
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    data = _json_body(request)
    customer_name = data.get('customer_name', '').strip()
    customer_phone = data.get('customer_phone', '').strip()
    booking_type = data.get('booking_type', '').strip()
    party_date_str = data.get('party_date', '').strip()

    if not customer_name:
        return JsonResponse({'success': False, 'error': gettext('customer_name is required')}, status=400)
    if not customer_phone:
        return JsonResponse({'success': False, 'error': gettext('customer_phone is required')}, status=400)
    if booking_type not in dict(PartyBooking.BOOKING_TYPE_CHOICES):
        return JsonResponse({'success': False, 'error': gettext('Invalid booking_type')}, status=400)
    if not party_date_str:
        return JsonResponse({'success': False, 'error': gettext('party_date is required')}, status=400)

    try:
        party_date = date.fromisoformat(party_date_str)
    except ValueError:
        return JsonResponse({'success': False, 'error': gettext('Invalid party_date format')}, status=400)

    # Parse optional party_time
    party_time = None
    party_time_str = (data.get('party_time') or '').strip()
    if party_time_str:
        from datetime import time as dt_time
        try:
            parts = party_time_str.split(':')
            party_time = dt_time(int(parts[0]), int(parts[1]))
        except (ValueError, IndexError):
            pass

    # Hall
    hall = None
    hall_price = Decimal('0.00')
    if booking_type == 'with_hall':
        hall_id = data.get('hall_id')
        if hall_id:
            try:
                hall = PartyHall.objects.get(pk=hall_id, is_active=True)
                hall_price = hall.price
            except PartyHall.DoesNotExist:
                return JsonResponse({'success': False, 'error': gettext('Hall not found')}, status=404)
        else:
            return JsonResponse({'success': False, 'error': gettext('Hall is required.')}, status=400)

    # Custom charges
    try:
        custom_charges = Decimal(str(data.get('custom_charges', 0)))
    except (InvalidOperation, TypeError):
        custom_charges = Decimal('0.00')

    # Advance
    try:
        advance_paid = Decimal(str(data.get('advance_paid', 0)))
    except (InvalidOperation, TypeError):
        advance_paid = Decimal('0.00')

    # GST rate
    gst_rate = None
    gst_rate_id = data.get('gst_rate_id')
    if gst_rate_id:
        try:
            gst_rate = GSTRate.objects.get(pk=gst_rate_id, is_active=True)
        except GSTRate.DoesNotExist:
            pass

    # Create booking
    booking = PartyBooking.objects.create(
        booking_number=PartyBooking.generate_booking_number(),
        booking_type=booking_type,
        customer_name=customer_name,
        customer_phone=customer_phone,
        customer_email=data.get('customer_email', '').strip(),
        notes=data.get('notes', '').strip(),
        party_date=party_date,
        party_time=party_time,
        members=int(data.get('members', 1)),
        event_type=data.get('event_type', '').strip(),
        hall=hall,
        hall_price=hall_price,
        custom_charges=custom_charges,
        custom_charges_note=data.get('custom_charges_note', '').strip(),
        advance_paid=advance_paid,
        gst_rate=gst_rate,
    )

    # Add menu items
    for item_data in data.get('menu_items', []):
        menu_item_id = item_data.get('menu_item_id')
        qty = int(item_data.get('quantity', 1))
        if menu_item_id:
            try:
                mi = MenuItem.objects.get(pk=menu_item_id)
                line_total = _line_total(mi.price, qty)
                PartyMenuItem.objects.create(
                    booking=booking,
                    menu_item=mi,
                    item_name_en=mi.name_en,
                    item_name_hi=mi.name_hi,
                    quantity=qty,
                    price=mi.price,
                    total=line_total,
                )
            except MenuItem.DoesNotExist:
                pass

    # Add accessories
    for acc_data in data.get('accessories', []):
        acc_id = acc_data.get('accessory_id')
        qty = int(acc_data.get('quantity', 1))
        if acc_id:
            try:
                acc = PartyAccessory.objects.get(pk=acc_id, is_active=True)
                line_total = _line_total(acc.price, qty)
                PartyAccessoryBooking.objects.create(
                    booking=booking,
                    accessory=acc,
                    accessory_name_en=acc.name_en,
                    accessory_name_hi=acc.name_hi,
                    quantity=qty,
                    price=acc.price,
                    total=line_total,
                )
            except PartyAccessory.DoesNotExist:
                pass

    # Recalculate totals
    _recalculate_party_booking(booking)

    return JsonResponse({
        'success': True,
        'booking_id': booking.id,
        'booking_number': booking.booking_number,
        'total': str(booking.total),
    })


@csrf_exempt
def api_party_update(request, booking_id):
    """POST: Update booking fields (customer info, date, members, notes, advance, custom charges, gst_rate_id)."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    booking = get_object_or_404(PartyBooking, pk=booking_id, is_deleted=False)
    data = _json_body(request)

    if 'customer_name' in data:
        booking.customer_name = data['customer_name'].strip()
    if 'customer_phone' in data:
        booking.customer_phone = data['customer_phone'].strip()
    if 'customer_email' in data:
        booking.customer_email = data['customer_email'].strip()
    if 'notes' in data:
        booking.notes = data['notes'].strip()
    if 'party_date' in data:
        try:
            booking.party_date = date.fromisoformat(data['party_date'].strip())
        except ValueError:
            pass
    if 'party_time' in data:
        party_time_str = data['party_time'].strip() if data['party_time'] else ''
        if party_time_str:
            from datetime import time as dt_time
            try:
                parts = party_time_str.split(':')
                booking.party_time = dt_time(int(parts[0]), int(parts[1]))
            except (ValueError, IndexError):
                pass
        else:
            booking.party_time = None
    if 'members' in data:
        booking.members = int(data['members'])
    if 'event_type' in data:
        booking.event_type = data['event_type'].strip()
    if 'advance_paid' in data:
        try:
            booking.advance_paid = Decimal(str(data['advance_paid']))
        except (InvalidOperation, TypeError):
            pass
    if 'custom_charges' in data:
        try:
            booking.custom_charges = Decimal(str(data['custom_charges']))
        except (InvalidOperation, TypeError):
            pass
    if 'custom_charges_note' in data:
        booking.custom_charges_note = data['custom_charges_note'].strip()
    if 'status' in data and data['status'] in dict(PartyBooking.STATUS_CHOICES):
        booking.status = data['status']

    # GST rate
    if 'gst_rate_id' in data:
        gst_rate_id = data['gst_rate_id']
        if gst_rate_id:
            try:
                booking.gst_rate = GSTRate.objects.get(pk=gst_rate_id, is_active=True)
            except GSTRate.DoesNotExist:
                booking.gst_rate = None
        else:
            booking.gst_rate = None

    # Hall update
    if 'hall_id' in data:
        hall_id = data['hall_id']
        if hall_id:
            try:
                hall = PartyHall.objects.get(pk=hall_id, is_active=True)
                booking.hall = hall
                booking.hall_price = hall.price
            except PartyHall.DoesNotExist:
                pass
        else:
            booking.hall = None
            booking.hall_price = Decimal('0.00')

    booking.save()
    _recalculate_party_booking(booking)

    return JsonResponse({
        'success': True,
        'booking_id': booking.id,
        'total': str(booking.total),
    })


@csrf_exempt
def api_party_delete(request, booking_id):
    """POST: Soft delete (is_deleted=True)."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    booking = get_object_or_404(PartyBooking, pk=booking_id)
    booking.is_deleted = True
    booking.save(update_fields=['is_deleted'])
    return JsonResponse({'success': True})


# ═══════════════════════════════════════════════════════════════════════════════
# PARTY BOOKING — API: MENU ITEMS
# ═══════════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_party_menu_items(request, booking_id):
    """POST: Add menu items to booking. Payload: {items: [{menu_item_id, quantity}]}"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    booking = get_object_or_404(PartyBooking, pk=booking_id, is_deleted=False)
    data = _json_body(request)
    items_data = data.get('items', [])
    added = []

    for item_data in items_data:
        menu_item_id = item_data.get('menu_item_id')
        qty = int(item_data.get('quantity', 1))
        if menu_item_id:
            try:
                mi = MenuItem.objects.get(pk=menu_item_id)
                line_total = _line_total(mi.price, qty)
                pmi = PartyMenuItem.objects.create(
                    booking=booking,
                    menu_item=mi,
                    item_name_en=mi.name_en,
                    item_name_hi=mi.name_hi,
                    quantity=qty,
                    price=mi.price,
                    total=line_total,
                )
                added.append(pmi.id)
            except MenuItem.DoesNotExist:
                pass

    _recalculate_party_booking(booking)

    return JsonResponse({
        'success': True,
        'added': added,
        'menu_total': str(booking.menu_total),
        'total': str(booking.total),
    })


@csrf_exempt
def api_party_menu_item_delete(request, booking_id, item_id):
    """POST: Delete a menu item from booking."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    booking = get_object_or_404(PartyBooking, pk=booking_id, is_deleted=False)
    pmi = get_object_or_404(PartyMenuItem, pk=item_id, booking=booking)
    pmi.delete()
    _recalculate_party_booking(booking)

    return JsonResponse({
        'success': True,
        'menu_total': str(booking.menu_total),
        'total': str(booking.total),
    })


# ═══════════════════════════════════════════════════════════════════════════════
# PARTY BOOKING — API: ACCESSORIES
# ═══════════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_party_accessories(request, booking_id):
    """POST: Add/update accessories. Payload: {accessories: [{accessory_id, quantity}]}"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    booking = get_object_or_404(PartyBooking, pk=booking_id, is_deleted=False)
    data = _json_body(request)
    accessories_data = data.get('accessories', [])
    added = []

    for acc_data in accessories_data:
        acc_id = acc_data.get('accessory_id')
        qty = int(acc_data.get('quantity', 1))
        if acc_id:
            try:
                acc = PartyAccessory.objects.get(pk=acc_id, is_active=True)
                line_total = _line_total(acc.price, qty)
                pab = PartyAccessoryBooking.objects.create(
                    booking=booking,
                    accessory=acc,
                    accessory_name_en=acc.name_en,
                    accessory_name_hi=acc.name_hi,
                    quantity=qty,
                    price=acc.price,
                    total=line_total,
                )
                added.append(pab.id)
            except PartyAccessory.DoesNotExist:
                pass

    _recalculate_party_booking(booking)

    return JsonResponse({
        'success': True,
        'added': added,
        'accessories_total': str(booking.accessories_total),
        'total': str(booking.total),
    })


@csrf_exempt
def api_party_accessory_delete(request, booking_id, acc_id):
    """POST: Delete accessory from booking."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    booking = get_object_or_404(PartyBooking, pk=booking_id, is_deleted=False)
    pab = get_object_or_404(PartyAccessoryBooking, pk=acc_id, booking=booking)
    pab.delete()
    _recalculate_party_booking(booking)

    return JsonResponse({
        'success': True,
        'accessories_total': str(booking.accessories_total),
        'total': str(booking.total),
    })


# ═══════════════════════════════════════════════════════════════════════════════
# PARTY BOOKING — API: BILL GENERATION
# ═══════════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_party_generate_bill(request, booking_id):
    """
    POST: Generate bill for completed party.
    Creates Bill with bill_type='party', creates BillItems for hall,
    menu items, accessories, custom charges. Applies GST. Links bill to booking.
    Sets status='billed'.
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    booking = get_object_or_404(
        PartyBooking.objects.select_related('hall', 'gst_rate'),
        pk=booking_id, is_deleted=False,
    )

    if booking.bill:
        return JsonResponse({'success': True, 'bill_id': booking.bill_id, 'bill_number': booking.bill.bill_number})
    if booking.status == 'cancelled':
        return JsonResponse({'success': False, 'error': gettext('Cannot bill a cancelled party')}, status=409)

    data = _json_body(request)
    lang = data.get('language', _lang(request))

    # Ensure totals are current
    _recalculate_party_booking(booking)

    # Create bill
    bill = Bill.objects.create(
        bill_number=Bill.generate_bill_number(),
        customer_name=booking.customer_name,
        customer_phone=booking.customer_phone,
        notes=f"Party #{booking.booking_number} | {booking.get_booking_type_display()} | {booking.event_type}".strip(' |'),
        subtotal=booking.subtotal,
        gst_rate=booking.gst_rate,
        gst_amount=booking.gst_amount,
        total=booking.total,
        bill_type='party',
        advance_paid=booking.advance_paid,
        language=lang,
    )

    # Hall charge line item
    if booking.hall and booking.hall_price > 0:
        hall_label_en = f"Hall: {booking.hall.name_en}"
        hall_label_hi = f"हॉल: {booking.hall.name_hi or booking.hall.name_en}"
        BillItem.objects.create(
            bill=bill,
            menu_item=None,
            item_name_en=hall_label_en,
            item_name_hi=hall_label_hi,
            quantity=1,
            price=booking.hall_price,
            total=booking.hall_price,
        )

    # Menu item line items
    for pmi in booking.menu_items.all():
        BillItem.objects.create(
            bill=bill,
            menu_item=pmi.menu_item,
            item_name_en=pmi.item_name_en,
            item_name_hi=pmi.item_name_hi,
            quantity=pmi.quantity,
            price=pmi.price,
            total=pmi.total,
        )

    # Accessory line items
    for pab in booking.booked_accessories.all():
        BillItem.objects.create(
            bill=bill,
            menu_item=None,
            item_name_en=pab.accessory_name_en,
            item_name_hi=pab.accessory_name_hi,
            quantity=pab.quantity,
            price=pab.price,
            total=pab.total,
        )

    # Custom charges line item
    if booking.custom_charges > 0:
        custom_label_en = f"gettext(Custom Charges: ){booking.custom_charges_note}" if booking.custom_charges_note else gettext("Custom Charges")
        custom_label_hi = f"कस्टम शुल्क: {booking.custom_charges_note}" if booking.custom_charges_note else "कस्टम शुल्क"
        BillItem.objects.create(
            bill=bill,
            menu_item=None,
            item_name_en=custom_label_en,
            item_name_hi=custom_label_hi,
            quantity=1,
            price=booking.custom_charges,
            total=booking.custom_charges,
        )

    # Link bill to booking
    booking.bill = bill
    booking.status = 'billed'
    booking.save(update_fields=['bill', 'status', 'updated_at'])

    return JsonResponse({
        'success': True,
        'bill_id': bill.id,
        'bill_number': bill.bill_number,
        'total': str(bill.total),
    })


@csrf_exempt
def api_party_recalculate(request, booking_id):
    """GET: Read stored totals. POST: Recalculate an open booking."""
    booking = get_object_or_404(PartyBooking, pk=booking_id, is_deleted=False)
    if request.method == 'POST':
        _recalculate_party_booking(booking)

    return JsonResponse({
        'success': True,
        'hall_price': str(booking.hall_price),
        'menu_total': str(booking.menu_total),
        'accessories_total': str(booking.accessories_total),
        'custom_charges': str(booking.custom_charges),
        'subtotal': str(booking.subtotal),
        'gst_amount': str(booking.gst_amount),
        'total': str(booking.total),
        'advance_paid': str(booking.advance_paid),
    })


# ═══════════════════════════════════════════════════════════════════════════════
# PARTY BOOKING — API: HALLS CRUD
# ═══════════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_halls(request):
    """GET: List all active halls."""
    halls = PartyHall.objects.filter(is_active=True)
    data = []
    for h in halls:
        data.append({
            'id': h.id,
            'name_en': h.name_en,
            'name_hi': h.name_hi,
            'capacity': h.capacity,
            'price': str(h.price),
            'description_en': h.description_en,
            'description_hi': h.description_hi,
            'is_active': h.is_active,
        })
    return JsonResponse({'success': True, 'halls': data})


@csrf_exempt
def api_hall_create(request):
    """POST: Create a hall."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    body = _json_body(request)
    name_en = body.get('name_en', '').strip()
    if not name_en:
        return JsonResponse({'success': False, 'error': gettext('name_en is required')}, status=400)

    try:
        price = Decimal(str(body.get('price', 0)))
    except (InvalidOperation, TypeError):
        return JsonResponse({'success': False, 'error': gettext('Invalid price')}, status=400)

    hall = PartyHall.objects.create(
        name_en=name_en,
        name_hi=body.get('name_hi', '').strip(),
        capacity=int(body.get('capacity', 50)),
        price=price,
        description_en=body.get('description_en', '').strip(),
        description_hi=body.get('description_hi', '').strip(),
        is_active=body.get('is_active', True),
    )
    return JsonResponse({'success': True, 'id': hall.id, 'name_en': hall.name_en})


@csrf_exempt
def api_hall_update(request, hall_id):
    """POST: Update a hall."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    hall = get_object_or_404(PartyHall, pk=hall_id)
    body = _json_body(request)

    if 'name_en' in body:
        hall.name_en = body['name_en'].strip()
    if 'name_hi' in body:
        hall.name_hi = body['name_hi'].strip()
    if 'capacity' in body:
        hall.capacity = int(body['capacity'])
    if 'price' in body:
        try:
            hall.price = Decimal(str(body['price']))
        except (InvalidOperation, TypeError):
            pass
    if 'description_en' in body:
        hall.description_en = body['description_en'].strip()
    if 'description_hi' in body:
        hall.description_hi = body['description_hi'].strip()
    if 'is_active' in body:
        hall.is_active = bool(body['is_active'])
    hall.save()

    return JsonResponse({'success': True, 'id': hall.id})


@csrf_exempt
def api_hall_delete(request, hall_id):
    """POST: Delete a hall."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    hall = get_object_or_404(PartyHall, pk=hall_id)
    hall.is_active = False
    hall.save(update_fields=['is_active'])
    return JsonResponse({'success': True})


# ═══════════════════════════════════════════════════════════════════════════════
# PARTY BOOKING — API: ACCESSORIES CRUD
# ═══════════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_accessories(request):
    """GET: List all active accessories."""
    accessories = PartyAccessory.objects.filter(is_active=True)
    data = []
    for a in accessories:
        data.append({
            'id': a.id,
            'name_en': a.name_en,
            'name_hi': a.name_hi,
            'price': str(a.price),
            'description_en': a.description_en,
            'description_hi': a.description_hi,
            'is_active': a.is_active,
        })
    return JsonResponse({'success': True, 'accessories': data})


@csrf_exempt
def api_accessory_create(request):
    """POST: Create an accessory."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    body = _json_body(request)
    name_en = body.get('name_en', '').strip()
    if not name_en:
        return JsonResponse({'success': False, 'error': gettext('name_en is required')}, status=400)

    try:
        price = Decimal(str(body.get('price', 0)))
    except (InvalidOperation, TypeError):
        return JsonResponse({'success': False, 'error': gettext('Invalid price')}, status=400)

    acc = PartyAccessory.objects.create(
        name_en=name_en,
        name_hi=body.get('name_hi', '').strip(),
        price=price,
        description_en=body.get('description_en', '').strip(),
        description_hi=body.get('description_hi', '').strip(),
        is_active=body.get('is_active', True),
    )
    return JsonResponse({'success': True, 'id': acc.id, 'name_en': acc.name_en})


@csrf_exempt
def api_accessory_update(request, acc_id):
    """POST: Update an accessory."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    acc = get_object_or_404(PartyAccessory, pk=acc_id)
    body = _json_body(request)

    if 'name_en' in body:
        acc.name_en = body['name_en'].strip()
    if 'name_hi' in body:
        acc.name_hi = body['name_hi'].strip()
    if 'price' in body:
        try:
            acc.price = Decimal(str(body['price']))
        except (InvalidOperation, TypeError):
            pass
    if 'description_en' in body:
        acc.description_en = body['description_en'].strip()
    if 'description_hi' in body:
        acc.description_hi = body['description_hi'].strip()
    if 'is_active' in body:
        acc.is_active = bool(body['is_active'])
    acc.save()

    return JsonResponse({'success': True, 'id': acc.id})


@csrf_exempt
def api_accessory_delete(request, acc_id):
    """POST: Delete an accessory."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': gettext('POST required')}, status=405)

    acc = get_object_or_404(PartyAccessory, pk=acc_id)
    acc.is_active = False
    acc.save(update_fields=['is_active'])
    return JsonResponse({'success': True})


# ═══════════════════════════════════════════════════════════════════════════════
# PARTY BOOKING — API: DASHBOARD UPCOMING PARTIES
# ═══════════════════════════════════════════════════════════════════════════════

@csrf_exempt
def api_upcoming_parties(request):
    """GET: Returns upcoming parties (next 7 days) for dashboard widget."""
    today = timezone.localdate()
    parties = PartyBooking.objects.filter(
        party_date__gte=today,
        party_date__lte=today + timedelta(days=7),
        status__in=['upcoming', 'ongoing'],
        is_deleted=False,
    ).select_related('hall')[:10]

    data = []
    for p in parties:
        data.append({
            'id': p.id,
            'booking_number': p.booking_number,
            'booking_type': p.booking_type,
            'booking_type_display': p.get_booking_type_display(),
            'customer_name': p.customer_name,
            'customer_phone': p.customer_phone,
            'party_date': p.party_date.isoformat(),
            'party_time': p.party_time.strftime('%H:%M') if p.party_time else '',
            'members': p.members,
            'event_type': p.event_type,
            'hall_name': p.hall.name_en if p.hall else '',
            'total': str(p.total),
            'advance_paid': str(p.advance_paid),
            'status': p.status,
        })

    return JsonResponse({'success': True, 'upcoming_parties': data})
