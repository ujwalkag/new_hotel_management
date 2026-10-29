# -*- coding: utf-8 -*-
"""
Admin registration for all core models.
"""
from django.contrib import admin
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


@admin.register(MenuCategory)
class MenuCategoryAdmin(admin.ModelAdmin):
    list_display = ('name_en', 'name_hi', 'is_active', 'display_order')
    list_editable = ('is_active', 'display_order')
    search_fields = ('name_en', 'name_hi')


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = ('name_en', 'category', 'price', 'is_veg', 'is_available', 'display_order')
    list_editable = ('price', 'is_available', 'display_order')
    list_filter = ('category', 'is_veg', 'is_available')
    search_fields = ('name_en', 'name_hi')


@admin.register(GSTRate)
class GSTRateAdmin(admin.ModelAdmin):
    list_display = ('name', 'percentage', 'is_active')
    list_editable = ('is_active',)


class BillItemInline(admin.TabularInline):
    model = BillItem
    extra = 0
    readonly_fields = ('menu_item', 'item_name_en', 'item_name_hi', 'quantity', 'price', 'total')


@admin.register(Bill)
class BillAdmin(admin.ModelAdmin):
    list_display = ('bill_number', 'customer_name', 'subtotal', 'gst_amount', 'total', 'bill_type', 'is_deleted', 'created_at')
    list_filter = ('bill_type', 'is_deleted', 'language')
    search_fields = ('bill_number', 'customer_name', 'customer_phone')
    inlines = [BillItemInline]


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_number', 'table_number', 'customer_name', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('order_number', 'table_number', 'customer_name')
    inlines = [OrderItemInline]


@admin.register(HotelSettings)
class HotelSettingsAdmin(admin.ModelAdmin):
    list_display = ('key', 'value')
    search_fields = ('key',)


# ── Room Management ──────────────────────────────────────────────────────────

@admin.register(RoomType)
class RoomTypeAdmin(admin.ModelAdmin):
    list_display = ('name_en', 'name_hi', 'room_category', 'price_per_night', 'is_active')
    list_editable = ('price_per_night', 'is_active')
    list_filter = ('room_category', 'is_active')
    search_fields = ('name_en', 'name_hi')


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ('room_number', 'room_type', 'floor', 'status', 'is_active')
    list_editable = ('status', 'is_active')
    list_filter = ('status', 'room_type', 'is_active')
    search_fields = ('room_number',)


class RoomFoodOrderInline(admin.TabularInline):
    model = RoomFoodOrder
    extra = 0
    readonly_fields = ('menu_item', 'item_name_en', 'quantity', 'price', 'total', 'ordered_at')


@admin.register(RoomBooking)
class RoomBookingAdmin(admin.ModelAdmin):
    list_display = ('booking_number', 'room', 'guest_name', 'guest_phone', 'status', 'check_in', 'check_out')
    list_filter = ('status',)
    search_fields = ('booking_number', 'guest_name', 'guest_phone', 'guest_aadhaar')
    inlines = [RoomFoodOrderInline]


@admin.register(RoomFoodOrder)
class RoomFoodOrderAdmin(admin.ModelAdmin):
    list_display = ('booking', 'item_name_en', 'quantity', 'price', 'total', 'ordered_at')
    list_filter = ('ordered_at',)
    search_fields = ('item_name_en',)


@admin.register(UpcomingBooking)
class UpcomingBookingAdmin(admin.ModelAdmin):
    list_display = ('guest_name', 'guest_phone', 'room', 'room_type', 'check_in_date', 'check_out_date', 'advance_paid', 'status')
    list_filter = ('status', 'check_in_date')
    search_fields = ('guest_name', 'guest_phone')


# ── Party Booking ────────────────────────────────────────────────────────────

@admin.register(PartyHall)
class PartyHallAdmin(admin.ModelAdmin):
    list_display = ('name_en', 'name_hi', 'capacity', 'price', 'is_active')
    list_editable = ('price', 'is_active')
    search_fields = ('name_en', 'name_hi')


@admin.register(PartyAccessory)
class PartyAccessoryAdmin(admin.ModelAdmin):
    list_display = ('name_en', 'name_hi', 'price', 'is_active')
    list_editable = ('price', 'is_active')
    search_fields = ('name_en', 'name_hi')


class PartyMenuItemInline(admin.TabularInline):
    model = PartyMenuItem
    extra = 0
    readonly_fields = ('menu_item', 'item_name_en', 'item_name_hi', 'quantity', 'price', 'total')


class PartyAccessoryBookingInline(admin.TabularInline):
    model = PartyAccessoryBooking
    extra = 0
    readonly_fields = ('accessory', 'accessory_name_en', 'accessory_name_hi', 'quantity', 'price', 'total')


@admin.register(PartyBooking)
class PartyBookingAdmin(admin.ModelAdmin):
    list_display = ('booking_number', 'booking_type', 'customer_name', 'customer_phone',
                     'party_date', 'members', 'total', 'status', 'is_deleted')
    list_filter = ('booking_type', 'status', 'is_deleted', 'party_date')
    search_fields = ('booking_number', 'customer_name', 'customer_phone')
    inlines = [PartyMenuItemInline, PartyAccessoryBookingInline]


@admin.register(PartyMenuItem)
class PartyMenuItemAdmin(admin.ModelAdmin):
    list_display = ('booking', 'item_name_en', 'quantity', 'price', 'total')
    search_fields = ('item_name_en',)


@admin.register(PartyAccessoryBooking)
class PartyAccessoryBookingAdmin(admin.ModelAdmin):
    list_display = ('booking', 'accessory_name_en', 'quantity', 'price', 'total')
    search_fields = ('accessory_name_en',)
