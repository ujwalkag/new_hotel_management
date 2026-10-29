# -*- coding: utf-8 -*-
"""
Core models for Hotel Management — menu, billing, orders, settings.
All user-facing text fields have both English (_en) and Hindi (_hi) variants.
"""
from django.utils.translation import gettext_lazy
from django.db import models
from django.utils import timezone
import uuid
from decimal import Decimal


class MenuCategory(models.Model):
    name_en = models.CharField(max_length=100)
    name_hi = models.CharField(max_length=100, blank=True, default='')
    is_active = models.BooleanField(default=True)
    display_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'name_en']
        verbose_name_plural = 'Menu Categories'

    def __str__(self):
        return self.name_en

    def get_name(self, lang='en'):
        if lang == 'hi' and self.name_hi:
            return self.name_hi
        return self.name_en


class MenuItem(models.Model):
    category = models.ForeignKey(
        MenuCategory, on_delete=models.CASCADE, related_name='items'
    )
    name_en = models.CharField(max_length=200)
    name_hi = models.CharField(max_length=200, blank=True, default='')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    is_available = models.BooleanField(default=True)
    is_veg = models.BooleanField(default=True)
    description_en = models.TextField(blank=True, default='')
    description_hi = models.TextField(blank=True, default='')
    display_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'name_en']

    def __str__(self):
        return f"{self.name_en} - ₹{self.price}"

    def get_name(self, lang='en'):
        if lang == 'hi' and self.name_hi:
            return self.name_hi
        return self.name_en

    def get_description(self, lang='en'):
        if lang == 'hi' and self.description_hi:
            return self.description_hi
        return self.description_en


class GSTRate(models.Model):
    name = models.CharField(max_length=50)  # e.g. "GST 5%", "GST 12%"
    percentage = models.DecimalField(max_digits=5, decimal_places=2)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['percentage']

    def __str__(self):
        return f"{self.name} ({self.percentage}%)"


class Bill(models.Model):
    BILL_TYPE_CHOICES = [
        ('manual', gettext_lazy('Manual')),
        ('order', gettext_lazy('Order')),
        ('room', gettext_lazy('Room')),
        ('party', gettext_lazy('Party')),
    ]
    LANGUAGE_CHOICES = [
        ('en', 'English'),
        ('hi', gettext_lazy('Hindi')),
    ]

    bill_number = models.CharField(max_length=20, unique=True)
    customer_name = models.CharField(max_length=200, blank=True, default='')
    customer_phone = models.CharField(max_length=15, blank=True, default='')
    notes = models.TextField(blank=True, default='')

    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    gst_rate = models.ForeignKey(
        GSTRate, on_delete=models.SET_NULL, null=True, blank=True
    )
    gst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    gst_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    advance_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    bill_type = models.CharField(
        max_length=10, choices=BILL_TYPE_CHOICES, default='manual'
    )
    language = models.CharField(
        max_length=2, choices=LANGUAGE_CHOICES, default='en'
    )

    order = models.OneToOneField(
        'Order', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='bill'
    )

    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Bill #{self.bill_number}"

    def save(self, *args, **kwargs):
        if self._state.adding:
            self.gst_percentage = self.gst_rate.percentage if self.gst_rate_id else 0
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def balance_due(self):
        return max(self.total - self.advance_paid, Decimal('0.00'))

    @property
    def refund_due(self):
        return max(self.advance_paid - self.total, Decimal('0.00'))

    @staticmethod
    def generate_bill_number():
        today = timezone.localdate()
        prefix = today.strftime('B%y%m%d')
        last_bill = (
            Bill.objects
            .filter(bill_number__startswith=prefix)
            .order_by('-bill_number')
            .first()
        )
        if last_bill:
            last_num = int(last_bill.bill_number[-4:])
            return f"{prefix}{last_num + 1:04d}"
        return f"{prefix}0001"


class BillItem(models.Model):
    bill = models.ForeignKey(
        Bill, on_delete=models.CASCADE, related_name='items'
    )
    menu_item = models.ForeignKey(
        MenuItem, on_delete=models.SET_NULL, null=True, blank=True
    )
    item_name_en = models.CharField(max_length=200)
    item_name_hi = models.CharField(max_length=200, blank=True, default='')
    quantity = models.IntegerField(default=1)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return f"{self.item_name_en} x{self.quantity}"

    def get_name(self, lang='en'):
        if lang == 'hi' and self.item_name_hi:
            return self.item_name_hi
        return self.item_name_en


class Order(models.Model):
    STATUS_CHOICES = [
        ('new', gettext_lazy('New')),
        ('preparing', gettext_lazy('Preparing')),
        ('done', gettext_lazy('Done')),
        ('billed', gettext_lazy('Billed')),
        ('cancelled', gettext_lazy('Cancelled')),
    ]

    order_number = models.CharField(max_length=20, unique=True)
    table_number = models.CharField(max_length=20, blank=True, default='')
    customer_name = models.CharField(max_length=200, blank=True, default='')
    status = models.CharField(
        max_length=15, choices=STATUS_CHOICES, default='new'
    )
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Order #{self.order_number} - {self.status}"

    @staticmethod
    def generate_order_number():
        today = timezone.localdate()
        prefix = today.strftime('O%y%m%d')
        last_order = (
            Order.objects
            .filter(order_number__startswith=prefix)
            .order_by('-order_number')
            .first()
        )
        if last_order:
            last_num = int(last_order.order_number[-4:])
            return f"{prefix}{last_num + 1:04d}"
        return f"{prefix}0001"


class OrderItem(models.Model):
    STATUS_CHOICES = [
        ('pending', gettext_lazy('Pending')),
        ('preparing', gettext_lazy('Preparing')),
        ('done', gettext_lazy('Done')),
    ]

    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name='items'
    )
    menu_item = models.ForeignKey(
        MenuItem, on_delete=models.SET_NULL, null=True
    )
    item_name_en = models.CharField(max_length=200)
    item_name_hi = models.CharField(max_length=200, blank=True, default='')
    quantity = models.IntegerField(default=1)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    notes = models.CharField(max_length=500, blank=True, default='')
    status = models.CharField(
        max_length=15, choices=STATUS_CHOICES, default='pending'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.item_name_en} x{self.quantity} ({self.status})"


class HotelSettings(models.Model):
    key = models.CharField(max_length=100, unique=True)
    value = models.TextField(blank=True, default='')

    class Meta:
        verbose_name_plural = 'Hotel Settings'

    def __str__(self):
        return f"{self.key}: {self.value}"

    @classmethod
    def get(cls, key, default=''):
        try:
            return cls.objects.get(key=key).value
        except cls.DoesNotExist:
            return default

    @classmethod
    def set(cls, key, value):
        obj, _ = cls.objects.update_or_create(
            key=key, defaults={'value': value}
        )
        return obj


# ═══════════════════════════════════════════════════════════════════════════════
# ROOM MANAGEMENT
# ═══════════════════════════════════════════════════════════════════════════════

class RoomType(models.Model):
    name_en = models.CharField(max_length=100)  # e.g., "AC Deluxe"
    name_hi = models.CharField(max_length=100, blank=True, default='')
    room_category = models.CharField(
        max_length=10,
        choices=[('ac', gettext_lazy('AC')), ('non_ac', gettext_lazy('Non-AC'))],
        default='ac',
    )
    price_per_night = models.DecimalField(max_digits=10, decimal_places=2)
    description_en = models.TextField(blank=True, default='')
    description_hi = models.TextField(blank=True, default='')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name_en']

    def __str__(self):
        return f"{self.name_en} ({self.get_room_category_display()}) - ₹{self.price_per_night}/night"

    def get_name(self, lang='en'):
        if lang == 'hi' and self.name_hi:
            return self.name_hi
        return self.name_en


class Room(models.Model):
    STATUS_CHOICES = [
        ('available', gettext_lazy('Available')),
        ('booked', gettext_lazy('Booked')),
        ('maintenance', gettext_lazy('Maintenance')),
    ]
    room_number = models.CharField(max_length=20, unique=True)
    room_type = models.ForeignKey(RoomType, on_delete=models.CASCADE, related_name='rooms')
    floor = models.CharField(max_length=20, blank=True, default='')
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='available')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['room_number']

    def __str__(self):
        return f"Room {self.room_number} ({self.room_type.name_en})"


class RoomBooking(models.Model):
    STATUS_CHOICES = [
        ('active', gettext_lazy('Active')),
        ('checked_out', gettext_lazy('Checked Out')),
        ('cancelled', gettext_lazy('Cancelled')),
    ]

    booking_number = models.CharField(max_length=20, unique=True)
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name='bookings')

    # Required guest info
    guest_name = models.CharField(max_length=200)
    guest_aadhaar = models.CharField(max_length=12)
    guest_phone = models.CharField(max_length=15)

    # Optional
    guest_address = models.TextField(blank=True, default='')
    notes = models.TextField(blank=True, default='')

    # GSTIN (optional checkbox, can add/edit/delete)
    has_gstin = models.BooleanField(default=False)
    gstin_number = models.CharField(max_length=20, blank=True, default='')

    check_in = models.DateTimeField(auto_now_add=True)
    check_out = models.DateTimeField(null=True, blank=True)

    price_per_night = models.DecimalField(max_digits=10, decimal_places=2)  # snapshot from room type
    advance_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    reservation = models.OneToOneField(
        'UpcomingBooking', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='stay',
    )

    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='active')

    # Bill reference (created on checkout)
    bill = models.OneToOneField(
        'Bill', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='room_booking',
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['room'], condition=models.Q(status='active'),
                                    name='one_active_stay_per_room'),
        ]

    def __str__(self):
        return f"Booking #{self.booking_number} - Room {self.room.room_number}"

    @staticmethod
    def generate_booking_number():
        today = timezone.localdate()
        prefix = today.strftime('R%y%m%d')
        last = (
            RoomBooking.objects
            .filter(booking_number__startswith=prefix)
            .order_by('-booking_number')
            .first()
        )
        if last:
            last_num = int(last.booking_number[-4:])
            return f"{prefix}{last_num + 1:04d}"
        return f"{prefix}0001"

    def get_nights(self):
        end = self.check_out or timezone.now()
        delta = (timezone.localdate(end) - timezone.localdate(self.check_in)).days
        return max(delta, 1)  # minimum 1 night

    def get_room_total(self):
        return self.price_per_night * self.get_nights()


class RoomFoodOrder(models.Model):
    """Food items ordered from room during stay — links to restaurant menu."""
    booking = models.ForeignKey(RoomBooking, on_delete=models.CASCADE, related_name='food_orders')
    menu_item = models.ForeignKey('MenuItem', on_delete=models.SET_NULL, null=True)
    item_name_en = models.CharField(max_length=200)
    item_name_hi = models.CharField(max_length=200, blank=True, default='')
    quantity = models.IntegerField(default=1)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    notes = models.CharField(max_length=500, blank=True, default='')
    ordered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-ordered_at']

    def __str__(self):
        return f"{self.item_name_en} x{self.quantity} (Room {self.booking.room.room_number})"


class UpcomingBooking(models.Model):
    """Future reservations — not yet checked in."""
    STATUS_CHOICES = [
        ('pending', gettext_lazy('Pending')),
        ('confirmed', gettext_lazy('Confirmed')),
        ('done', gettext_lazy('Done')),       # Converted to active booking
        ('cancelled', gettext_lazy('Cancelled')),
    ]

    guest_name = models.CharField(max_length=200)
    guest_phone = models.CharField(max_length=15)
    room = models.ForeignKey(
        Room, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='upcoming_bookings',
    )
    room_type = models.ForeignKey(
        RoomType, on_delete=models.SET_NULL,
        null=True, blank=True,
    )

    check_in_date = models.DateField()
    check_out_date = models.DateField(null=True, blank=True)

    advance_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0, blank=True)
    notes = models.TextField(blank=True, default='')

    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='pending')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['check_in_date']

    def __str__(self):
        return f"{self.guest_name} - {self.check_in_date}"


# ═══════════════════════════════════════════════════════════════════════════════
# PARTY BOOKING
# ═══════════════════════════════════════════════════════════════════════════════

class PartyHall(models.Model):
    """Halls available for party bookings."""
    name_en = models.CharField(max_length=100)
    name_hi = models.CharField(max_length=100, blank=True, default='')
    capacity = models.IntegerField(default=50)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    description_en = models.TextField(blank=True, default='')
    description_hi = models.TextField(blank=True, default='')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name_en']

    def __str__(self):
        return f"{self.name_en} (Capacity: {self.capacity}) - ₹{self.price}"

    def get_name(self, lang='en'):
        if lang == 'hi' and self.name_hi:
            return self.name_hi
        return self.name_en


class PartyAccessory(models.Model):
    """Extra accessories like projector, speakers, DJ, decoration, etc."""
    name_en = models.CharField(max_length=100)
    name_hi = models.CharField(max_length=100, blank=True, default='')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    description_en = models.TextField(blank=True, default='')
    description_hi = models.TextField(blank=True, default='')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name_en']
        verbose_name_plural = 'Party Accessories'

    def __str__(self):
        return f"{self.name_en} - ₹{self.price}"

    def get_name(self, lang='en'):
        if lang == 'hi' and self.name_hi:
            return self.name_hi
        return self.name_en


class PartyBooking(models.Model):
    """Main party booking record."""
    BOOKING_TYPE_CHOICES = [
        ('without_hall', gettext_lazy('Without Hall')),
        ('with_hall', gettext_lazy('With Hall')),
        ('custom', gettext_lazy('Customised')),
    ]
    STATUS_CHOICES = [
        ('upcoming', gettext_lazy('Upcoming')),
        ('ongoing', gettext_lazy('Ongoing')),
        ('completed', gettext_lazy('Completed')),
        ('billed', gettext_lazy('Billed')),
        ('cancelled', gettext_lazy('Cancelled')),
    ]

    booking_number = models.CharField(max_length=20, unique=True)
    booking_type = models.CharField(max_length=15, choices=BOOKING_TYPE_CHOICES)

    # Customer info
    customer_name = models.CharField(max_length=200)
    customer_phone = models.CharField(max_length=15)
    customer_email = models.CharField(max_length=200, blank=True, default='')
    notes = models.TextField(blank=True, default='')

    # Party details
    party_date = models.DateField()
    party_time = models.TimeField(null=True, blank=True)
    members = models.IntegerField(default=1)
    event_type = models.CharField(max_length=100, blank=True, default='')  # Birthday, Anniversary, etc.

    # Hall (only for 'with_hall' type)
    hall = models.ForeignKey(PartyHall, on_delete=models.SET_NULL, null=True, blank=True, related_name='bookings')
    hall_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # Pricing
    menu_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    accessories_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    custom_charges = models.DecimalField(max_digits=12, decimal_places=2, default=0)  # for customised bookings
    custom_charges_note = models.CharField(max_length=500, blank=True, default='')  # description of custom charges
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    # GST
    gst_rate = models.ForeignKey('GSTRate', on_delete=models.SET_NULL, null=True, blank=True)
    gst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    # Advance
    advance_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='upcoming')

    # Bill reference
    bill = models.OneToOneField('Bill', on_delete=models.SET_NULL, null=True, blank=True, related_name='party_booking')

    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['party_date', 'party_time']

    def __str__(self):
        return f"Party #{self.booking_number} - {self.customer_name} ({self.get_booking_type_display()})"

    @staticmethod
    def generate_booking_number():
        today = timezone.localdate()
        prefix = today.strftime('P%y%m%d')
        last = PartyBooking.objects.filter(booking_number__startswith=prefix).order_by('-booking_number').first()
        if last:
            last_num = int(last.booking_number[-4:])
            return f"{prefix}{last_num + 1:04d}"
        return f"{prefix}0001"


class PartyMenuItem(models.Model):
    """Menu items selected for a party booking."""
    booking = models.ForeignKey(PartyBooking, on_delete=models.CASCADE, related_name='menu_items')
    menu_item = models.ForeignKey('MenuItem', on_delete=models.SET_NULL, null=True)
    item_name_en = models.CharField(max_length=200)
    item_name_hi = models.CharField(max_length=200, blank=True, default='')
    quantity = models.IntegerField(default=1)  # could be per-plate or total
    price = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return f"{self.item_name_en} x{self.quantity}"

    def get_name(self, lang='en'):
        if lang == 'hi' and self.item_name_hi:
            return self.item_name_hi
        return self.item_name_en


class PartyAccessoryBooking(models.Model):
    """Accessories booked for a party."""
    booking = models.ForeignKey(PartyBooking, on_delete=models.CASCADE, related_name='booked_accessories')
    accessory = models.ForeignKey(PartyAccessory, on_delete=models.SET_NULL, null=True)
    accessory_name_en = models.CharField(max_length=100)
    accessory_name_hi = models.CharField(max_length=100, blank=True, default='')
    quantity = models.IntegerField(default=1)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return f"{self.accessory_name_en} x{self.quantity}"
