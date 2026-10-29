# -*- coding: utf-8 -*-
"""
URL patterns for the core app.
"""
from django.urls import path
from . import views
from . import billing_api
from .validation import atomic_api

app_name = 'core'

urlpatterns = [
    path('api/bills/', billing_api.bills, name='api_bills'),
    path('api/bill/<int:bill_id>/', billing_api.bill_detail, name='api_bill_detail'),
    path('api/bill/<int:bill_id>/delete/', billing_api.bill_delete, name='api_bill_delete'),
    path('api/dashboard/stats/', billing_api.dashboard_stats, name='api_dashboard_stats'),
    path('api/settings/', billing_api.hotel_settings, name='api_settings'),
    # ── Pages ─────────────────────────────────────────────────────────────
    path('', views.dashboard_view, name='dashboard'),
    
    # Auth
    path('auth/login/', views.login_view, name='login'),
    path('auth/logout/', views.logout_view, name='logout'),
    path('auth/change-pin/', views.change_pin_view, name='change_pin'),

    # Billing
    path('billing/manual/', views.manual_bill_view, name='manual_bill'),
    path('billing/history/', views.bill_history_view, name='bill_history'),
    path('billing/detail/<int:bill_id>/', views.bill_detail_view, name='bill_detail'),
    path('billing/edit/<int:bill_id>/', views.bill_edit_view, name='bill_edit'),
    path('billing/delete/<int:bill_id>/', views.bill_delete_view, name='bill_delete'),
    path('billing/receipt/<int:bill_id>/', views.bill_receipt_view, name='bill_receipt'),

    # Kitchen / Orders
    path('kitchen/display/', views.kitchen_display_view, name='kitchen_display'),
    path('kitchen/orders/', views.order_app_view, name='order_app'),

    # Management
    path('manage/menu/', views.menu_manage_view, name='menu_manage'),
    path('manage/gst/', views.gst_manage_view, name='gst_manage'),
    path('manage/settings/', views.settings_view, name='settings'),

    # ── API endpoints ─────────────────────────────────────────────────────
    # Menu
    path('api/menu/', views.api_menu, name='api_menu'),
    path('api/menu/category/', views.api_menu_category, name='api_menu_category'),
    path('api/menu/item/', views.api_menu_item, name='api_menu_item'),
    path('api/menu/item/<int:item_id>/update/', views.api_menu_item, name='api_menu_item_update'),
    path('api/menu/category/<int:cat_id>/update/', views.api_menu_category, name='api_menu_category_update'),
    path('api/menu/item/<int:item_id>/delete/', views.api_menu_item_delete, name='api_menu_item_delete'),
    path('api/menu/category/<int:cat_id>/delete/', views.api_menu_category_delete, name='api_menu_category_delete'),

    # Billing
    path('api/bill/create/', views.api_create_bill, name='api_create_bill'),
    path('api/bill/<int:bill_id>/update/', views.api_update_bill, name='api_update_bill'),

    # Orders
    path('api/orders/', views.api_orders, name='api_orders'),
    path('api/order/create/', views.api_create_order, name='api_create_order'),
    path('api/order/<int:order_id>/update/', views.api_update_order, name='api_update_order'),
    path('api/order/<int:order_id>/items/', views.api_order_items, name='api_order_items'),
    path('api/order/<int:order_id>/done/', views.api_mark_order_done, name='api_mark_order_done'),

    # GST
    path('api/gst/', views.api_gst, name='api_gst'),
    path('api/gst/<int:gst_id>/update/', views.api_gst_update, name='api_gst_update'),
    path('api/gst/<int:gst_id>/delete/', views.api_gst_delete, name='api_gst_delete'),

    # Language / Settings
    path('api/set-language/', views.api_set_language, name='api_set_language'),
    path('api/settings/update/', views.api_settings_update, name='api_settings_update'),

    # ── Room Management Pages ──────────────────────────────────────────────
    path('rooms/', views.rooms_dashboard_view, name='rooms_dashboard'),
    path('rooms/types/', views.room_types_view, name='room_types'),
    path('rooms/booking/<int:booking_id>/', views.room_booking_detail_view, name='room_booking_detail'),
    path('rooms/upcoming/', views.upcoming_bookings_view, name='upcoming_bookings'),

    # ── Room Management API ────────────────────────────────────────────────
    path('api/room-types/', views.api_room_types, name='api_room_types'),
    path('api/room-types/<int:type_id>/update/', views.api_room_type_update, name='api_room_type_update'),
    path('api/room-types/<int:type_id>/delete/', views.api_room_type_delete, name='api_room_type_delete'),

    path('api/rooms/', views.api_rooms, name='api_rooms'),
    path('api/rooms/create/', views.api_room_create, name='api_room_create'),
    path('api/rooms/<int:room_id>/update/', views.api_room_update, name='api_room_update'),
    path('api/rooms/<int:room_id>/delete/', views.api_room_delete, name='api_room_delete'),

    path('api/room-booking/create/', views.api_room_booking_create, name='api_room_booking_create'),
    path('api/room-booking/<int:booking_id>/update/', views.api_room_booking_update, name='api_room_booking_update'),
    path('api/room-booking/<int:booking_id>/food-order/', views.api_room_food_order, name='api_room_food_order'),
    path('api/room-booking/<int:booking_id>/food-order/<int:food_id>/delete/', views.api_room_food_order_delete, name='api_room_food_order_delete'),
    path('api/room-booking/<int:booking_id>/checkout/', views.api_room_checkout, name='api_room_checkout'),
    path('api/room-booking/<int:booking_id>/cancel/', views.api_room_booking_cancel, name='api_room_booking_cancel'),

    path('api/upcoming-bookings/', views.api_upcoming_bookings, name='api_upcoming_bookings'),
    path('api/upcoming-bookings/create/', views.api_upcoming_booking_create, name='api_upcoming_booking_create'),
    path('api/upcoming-bookings/<int:ub_id>/update/', views.api_upcoming_booking_update, name='api_upcoming_booking_update'),
    path('api/upcoming-bookings/<int:ub_id>/delete/', views.api_upcoming_booking_delete, name='api_upcoming_booking_delete'),
    path('api/upcoming-bookings/<int:ub_id>/mark-done/', views.api_upcoming_booking_mark_done, name='api_upcoming_booking_mark_done'),

    # ── Party Booking Pages ──────────────────────────────────────────────
    path('party/', views.party_list_view, name='party_list'),
    path('party/create/', views.party_create_view, name='party_create'),
    path('party/<int:booking_id>/', views.party_detail_view, name='party_detail'),
    path('party/<int:booking_id>/edit/', views.party_edit_view, name='party_edit'),
    path('party/halls/', views.party_halls_view, name='party_halls'),
    path('party/accessories/', views.party_accessories_view, name='party_accessories'),

    # ── Party Booking API ────────────────────────────────────────────────
    path('api/party/create/', views.api_party_create, name='api_party_create'),
    path('api/party/<int:booking_id>/update/', views.api_party_update, name='api_party_update'),
    path('api/party/<int:booking_id>/delete/', views.api_party_delete, name='api_party_delete'),
    path('api/party/<int:booking_id>/menu-items/', views.api_party_menu_items, name='api_party_menu_items'),
    path('api/party/<int:booking_id>/menu-items/<int:item_id>/delete/', views.api_party_menu_item_delete, name='api_party_menu_item_delete'),
    path('api/party/<int:booking_id>/accessories/', views.api_party_accessories, name='api_party_accessories'),
    path('api/party/<int:booking_id>/accessories/<int:acc_id>/delete/', views.api_party_accessory_delete, name='api_party_accessory_delete'),
    path('api/party/<int:booking_id>/generate-bill/', views.api_party_generate_bill, name='api_party_generate_bill'),
    path('api/party/<int:booking_id>/recalculate/', views.api_party_recalculate, name='api_party_recalculate'),

    path('api/halls/', views.api_halls, name='api_halls'),
    path('api/halls/create/', views.api_hall_create, name='api_hall_create'),
    path('api/halls/<int:hall_id>/update/', views.api_hall_update, name='api_hall_update'),
    path('api/halls/<int:hall_id>/delete/', views.api_hall_delete, name='api_hall_delete'),

    path('api/accessories/', views.api_accessories, name='api_accessories'),
    path('api/accessories/create/', views.api_accessory_create, name='api_accessory_create'),
    path('api/accessories/<int:acc_id>/update/', views.api_accessory_update, name='api_accessory_update'),
    path('api/accessories/<int:acc_id>/delete/', views.api_accessory_delete, name='api_accessory_delete'),

    path('api/upcoming-parties/', views.api_upcoming_parties, name='api_upcoming_parties'),
]

# Roll back API writes for explicit error responses as well as exceptions.
for pattern in urlpatterns:
    if str(pattern.pattern).startswith('api/'):
        pattern.callback = atomic_api(pattern.callback)
