"""Read APIs used by the desktop dashboard and billing screens."""
from datetime import date

from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.utils.translation import gettext
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import Bill, HotelSettings, Order, Room


def serialize_bill(bill, detail=False):
    data = {
        'id': bill.id, 'bill_number': bill.bill_number,
        'customer_name': bill.customer_name, 'customer_phone': bill.customer_phone,
        'notes': bill.notes, 'bill_type': bill.bill_type, 'language': bill.language,
        'created_at': bill.created_at.isoformat(),
        'subtotal': str(bill.subtotal), 'gst_amount': str(bill.gst_amount),
        'gst_percentage': str(bill.gst_percentage),
        'gst_rate_id': bill.gst_rate_id, 'total': str(bill.total),
        'advance_paid': str(bill.advance_paid), 'balance_due': str(bill.balance_due),
        'refund_due': str(bill.refund_due), 'items_count': bill.items.count(),
    }
    if detail:
        data['items'] = [{
            'id': item.id, 'menu_item_id': item.menu_item_id,
            'item_name_en': item.item_name_en, 'item_name_hi': item.item_name_hi,
            'name_en': item.item_name_en, 'name_hi': item.item_name_hi,
            'quantity': item.quantity, 'price': str(item.price), 'total': str(item.total),
        } for item in bill.items.all()]
    return data


@require_GET
def bills(request):
    queryset = Bill.objects.filter(is_deleted=False).select_related('gst_rate').prefetch_related('items')
    search = request.GET.get('search', '').strip()
    if search:
        queryset = queryset.filter(Q(bill_number__icontains=search) | Q(customer_name__icontains=search)
                                   | Q(customer_phone__icontains=search))
    kind = request.GET.get('bill_type')
    if kind:
        if kind not in dict(Bill.BILL_TYPE_CHOICES):
            return JsonResponse({'success': False, 'error': gettext('Invalid bill type')}, status=400)
        queryset = queryset.filter(bill_type=kind)
    try:
        for key, lookup in [('date_from', 'created_at__date__gte'), ('date_to', 'created_at__date__lte')]:
            if request.GET.get(key):
                queryset = queryset.filter(**{lookup: date.fromisoformat(request.GET[key])})
        per_page = int(request.GET.get('per_page', request.GET.get('limit', 20)))
        number = int(request.GET.get('page', 1))
        if not 1 <= per_page <= 100 or number < 1:
            raise ValueError
    except ValueError:
        return JsonResponse({'success': False, 'error': gettext('Invalid date or pagination')}, status=400)
    paginator = Paginator(queryset, per_page)
    page = paginator.get_page(number)
    return JsonResponse({
        'success': True, 'bills': [serialize_bill(b) for b in page],
        'total_pages': paginator.num_pages, 'page': page.number, 'count': paginator.count,
    })


@require_GET
def bill_detail(request, bill_id):
    bill = get_object_or_404(Bill.objects.select_related('gst_rate'), pk=bill_id, is_deleted=False)
    return JsonResponse({'success': True, 'bill': serialize_bill(bill, detail=True)})


@require_POST
def bill_delete(request, bill_id):
    bill = get_object_or_404(Bill, pk=bill_id)
    bill.is_deleted = True
    bill.save(update_fields=['is_deleted', 'updated_at'])
    return JsonResponse({'success': True})


@require_GET
def dashboard_stats(request):
    today = Bill.objects.filter(is_deleted=False, created_at__date=timezone.localdate())
    rooms = dict(Room.objects.filter(is_active=True).values_list('status').annotate(count=Count('id')))
    return JsonResponse({
        'success': True, 'total_bills': today.count(),
        'total_revenue': str(today.aggregate(total=Sum('total'))['total'] or 0),
        'pending_orders': Order.objects.filter(status='new').count(),
        'active_orders': Order.objects.filter(status__in=['new', 'preparing']).count(),
        'room_stats': {'total': sum(rooms.values()), 'available': rooms.get('available', 0),
                       'booked': rooms.get('booked', 0)},
    })


@require_GET
def hotel_settings(request):
    keys = ['hotel_name', 'hotel_name_hi', 'hotel_address', 'hotel_phone', 'hotel_gstin', 'default_language']
    return JsonResponse({'success': True, 'settings': {
        key: HotelSettings.get(key, 'hi' if key == 'default_language' else '') for key in keys
    }})
