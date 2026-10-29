# -*- coding: utf-8 -*-
"""
Seed the database with default GST rates, hotel settings, and sample menu.
Seed samples once for a fresh database; preserve existing hotel data on restart.
"""
from django.db import transaction


@transaction.atomic
def create_default_data():
    from core.models import GSTRate, HotelSettings, MenuCategory, MenuItem, RoomType, Room, PartyHall, PartyAccessory

    if HotelSettings.get('sample_data_initialized', '') == '1':
        return
    if MenuCategory.objects.exists() or Room.objects.exists():
        HotelSettings.set('sample_data_initialized', '1')
        return
    # ── GST rates ─────────────────────────────────────────────────────────
    gst_defaults = [
        {'name': 'GST 5%', 'percentage': 5.00},
        {'name': 'GST 12%', 'percentage': 12.00},
        {'name': 'GST 18%', 'percentage': 18.00},
    ]
    for gst in gst_defaults:
        GSTRate.objects.get_or_create(
            name=gst['name'],
            defaults={'percentage': gst['percentage']},
        )

    # ── Hotel settings ────────────────────────────────────────────────────
    settings_defaults = {
        'default_language': 'hi',
        'hotel_name': 'Hotel Restaurant',
        'hotel_name_hi': 'होटल रेस्टोरेंट',
        'hotel_address': '123 Main Street, City',
        'hotel_phone': '+91 98765 43210',
        'hotel_gstin': '22AAAAA0000A1Z5',
    }
    for key, value in settings_defaults.items():
        if not HotelSettings.objects.filter(key=key).exists():
            HotelSettings.set(key, value)

    # ── Sample menu categories and items ──────────────────────────────────
    categories_and_items = [
        {
            'name_en': 'Starters',
            'name_hi': 'स्टार्टर',
            'display_order': 1,
            'items': [
                {'name_en': 'Paneer Tikka', 'name_hi': 'पनीर टिक्का', 'price': 220, 'is_veg': True,
                 'description_en': 'Grilled cottage cheese with spices', 'description_hi': 'मसालों के साथ ग्रिल्ड पनीर'},
                {'name_en': 'Veg Spring Roll', 'name_hi': 'वेज स्प्रिंग रोल', 'price': 180, 'is_veg': True,
                 'description_en': 'Crispy rolls stuffed with vegetables', 'description_hi': 'सब्जियों से भरे कुरकुरे रोल'},
                {'name_en': 'Chicken Tikka', 'name_hi': 'चिकन टिक्का', 'price': 280, 'is_veg': False,
                 'description_en': 'Spiced grilled chicken pieces', 'description_hi': 'मसालेदार ग्रिल्ड चिकन'},
                {'name_en': 'Aloo Tikki', 'name_hi': 'आलू टिक्की', 'price': 120, 'is_veg': True,
                 'description_en': 'Crispy potato patties', 'description_hi': 'कुरकुरी आलू टिक्की'},
            ],
        },
        {
            'name_en': 'Main Course',
            'name_hi': 'मुख्य व्यंजन',
            'display_order': 2,
            'items': [
                {'name_en': 'Dal Makhani', 'name_hi': 'दाल मखनी', 'price': 240, 'is_veg': True,
                 'description_en': 'Creamy black lentils', 'description_hi': 'मलाईदार काली दाल'},
                {'name_en': 'Shahi Paneer', 'name_hi': 'शाही पनीर', 'price': 260, 'is_veg': True,
                 'description_en': 'Cottage cheese in rich gravy', 'description_hi': 'शाही ग्रेवी में पनीर'},
                {'name_en': 'Butter Chicken', 'name_hi': 'बटर चिकन', 'price': 320, 'is_veg': False,
                 'description_en': 'Chicken in creamy tomato sauce', 'description_hi': 'मक्खन टमाटर ग्रेवी में चिकन'},
                {'name_en': 'Chole Bhature', 'name_hi': 'छोले भटूरे', 'price': 180, 'is_veg': True,
                 'description_en': 'Spiced chickpeas with fried bread', 'description_hi': 'मसालेदार छोले भटूरे के साथ'},
                {'name_en': 'Mix Veg', 'name_hi': 'मिक्स वेज', 'price': 200, 'is_veg': True,
                 'description_en': 'Seasonal mixed vegetables', 'description_hi': 'मौसमी मिली-जुली सब्जियाँ'},
            ],
        },
        {
            'name_en': 'Breads',
            'name_hi': 'रोटी',
            'display_order': 3,
            'items': [
                {'name_en': 'Butter Naan', 'name_hi': 'बटर नान', 'price': 50, 'is_veg': True,
                 'description_en': 'Soft naan with butter', 'description_hi': 'मक्खन वाली नान'},
                {'name_en': 'Garlic Naan', 'name_hi': 'गार्लिक नान', 'price': 60, 'is_veg': True,
                 'description_en': 'Naan with garlic', 'description_hi': 'लहसुन वाली नान'},
                {'name_en': 'Tandoori Roti', 'name_hi': 'तंदूरी रोटी', 'price': 30, 'is_veg': True,
                 'description_en': 'Whole wheat bread from tandoor', 'description_hi': 'तंदूर में बनी रोटी'},
                {'name_en': 'Laccha Paratha', 'name_hi': 'लच्छा पराठा', 'price': 55, 'is_veg': True,
                 'description_en': 'Layered flatbread', 'description_hi': 'परतदार पराठा'},
            ],
        },
        {
            'name_en': 'Rice',
            'name_hi': 'चावल',
            'display_order': 4,
            'items': [
                {'name_en': 'Steamed Rice', 'name_hi': 'सादा चावल', 'price': 120, 'is_veg': True,
                 'description_en': 'Plain steamed basmati rice', 'description_hi': 'सादा बासमती चावल'},
                {'name_en': 'Jeera Rice', 'name_hi': 'जीरा चावल', 'price': 150, 'is_veg': True,
                 'description_en': 'Cumin tempered rice', 'description_hi': 'जीरे से छौंकी चावल'},
                {'name_en': 'Veg Biryani', 'name_hi': 'वेज बिरयानी', 'price': 220, 'is_veg': True,
                 'description_en': 'Vegetable layered rice', 'description_hi': 'सब्जियों वाली बिरयानी'},
                {'name_en': 'Chicken Biryani', 'name_hi': 'चिकन बिरयानी', 'price': 280, 'is_veg': False,
                 'description_en': 'Chicken layered rice', 'description_hi': 'चिकन बिरयानी'},
            ],
        },
        {
            'name_en': 'Beverages',
            'name_hi': 'पेय',
            'display_order': 5,
            'items': [
                {'name_en': 'Masala Chai', 'name_hi': 'मसाला चाय', 'price': 30, 'is_veg': True,
                 'description_en': 'Indian spiced tea', 'description_hi': 'भारतीय मसाला चाय'},
                {'name_en': 'Coffee', 'name_hi': 'कॉफ़ी', 'price': 50, 'is_veg': True,
                 'description_en': 'Hot coffee', 'description_hi': 'गरम कॉफ़ी'},
                {'name_en': 'Lassi (Sweet)', 'name_hi': 'लस्सी (मीठी)', 'price': 80, 'is_veg': True,
                 'description_en': 'Sweet yogurt drink', 'description_hi': 'मीठी लस्सी'},
                {'name_en': 'Fresh Lime Soda', 'name_hi': 'फ्रेश लाइम सोडा', 'price': 60, 'is_veg': True,
                 'description_en': 'Lime juice with soda', 'description_hi': 'नींबू सोडा'},
                {'name_en': 'Mango Shake', 'name_hi': 'मैंगो शेक', 'price': 100, 'is_veg': True,
                 'description_en': 'Mango milkshake', 'description_hi': 'आम का शेक'},
            ],
        },
    ]

    for cat_data in categories_and_items:
        cat, created = MenuCategory.objects.get_or_create(
            name_en=cat_data['name_en'],
            defaults={
                'name_hi': cat_data['name_hi'],
                'display_order': cat_data['display_order'],
            },
        )
        if created:
            order = 1
            for item_data in cat_data['items']:
                MenuItem.objects.get_or_create(
                    name_en=item_data['name_en'],
                    category=cat,
                    defaults={
                        'name_hi': item_data.get('name_hi', ''),
                        'price': item_data['price'],
                        'is_veg': item_data.get('is_veg', True),
                        'description_en': item_data.get('description_en', ''),
                        'description_hi': item_data.get('description_hi', ''),
                        'display_order': order,
                    },
                )
                order += 1

    # ── Room types ────────────────────────────────────────────────────────
    room_type_defaults = [
        {
            'name_en': 'AC Deluxe',
            'name_hi': 'एसी डीलक्स',
            'room_category': 'ac',
            'price_per_night': 2000,
            'description_en': 'Air conditioned deluxe room with premium amenities',
            'description_hi': 'प्रीमियम सुविधाओं वाला एसी डीलक्स कमरा',
        },
        {
            'name_en': 'AC Standard',
            'name_hi': 'एसी स्टैंडर्ड',
            'room_category': 'ac',
            'price_per_night': 1500,
            'description_en': 'Air conditioned standard room',
            'description_hi': 'एसी स्टैंडर्ड कमरा',
        },
        {
            'name_en': 'Non-AC Standard',
            'name_hi': 'नॉन-एसी स्टैंडर्ड',
            'room_category': 'non_ac',
            'price_per_night': 800,
            'description_en': 'Non-AC standard room with fan and basic amenities',
            'description_hi': 'पंखा और बुनियादी सुविधाओं वाला नॉन-एसी कमरा',
        },
        {
            'name_en': 'Non-AC Economy',
            'name_hi': 'नॉन-एसी इकॉनमी',
            'room_category': 'non_ac',
            'price_per_night': 500,
            'description_en': 'Budget-friendly non-AC room',
            'description_hi': 'बजट-अनुकूल नॉन-एसी कमरा',
        },
    ]

    room_type_map = {}
    for rt_data in room_type_defaults:
        rt, _ = RoomType.objects.get_or_create(
            name_en=rt_data['name_en'],
            defaults=rt_data,
        )
        room_type_map[rt.name_en] = rt

    # ── Sample rooms ──────────────────────────────────────────────────────
    sample_rooms = [
        {'room_number': '101', 'room_type': 'AC Deluxe', 'floor': '1'},
        {'room_number': '102', 'room_type': 'AC Deluxe', 'floor': '1'},
        {'room_number': '103', 'room_type': 'AC Standard', 'floor': '1'},
        {'room_number': '104', 'room_type': 'Non-AC Standard', 'floor': '1'},
        {'room_number': '105', 'room_type': 'Non-AC Economy', 'floor': '1'},
    ]
    for rm_data in sample_rooms:
        Room.objects.get_or_create(
            room_number=rm_data['room_number'],
            defaults={
                'room_type': room_type_map[rm_data['room_type']],
                'floor': rm_data['floor'],
            },
        )

    HotelSettings.set('sample_data_initialized', '1')
    print(f"  [setup] {MenuCategory.objects.count()} categories, "
          f"{MenuItem.objects.count()} items, "
          f"{GSTRate.objects.count()} GST rates, "
          f"{HotelSettings.objects.count()} settings, "
          f"{RoomType.objects.count()} room types, "
          f"{Room.objects.count()} rooms, "
          f"{PartyHall.objects.count()} party halls, "
          f"{PartyAccessory.objects.count()} party accessories")

    # ── Party Halls ──────────────────────────────────────────────────────
    party_hall_defaults = [
        {
            'name_en': 'Main Banquet Hall',
            'name_hi': 'मुख्य भोज कक्ष',
            'capacity': 200,
            'price': 15000,
            'description_en': 'Large banquet hall for weddings and grand celebrations',
            'description_hi': 'शादी और भव्य समारोहों के लिए बड़ा भोज कक्ष',
        },
        {
            'name_en': 'Conference Room',
            'name_hi': 'सम्मेलन कक्ष',
            'capacity': 50,
            'price': 5000,
            'description_en': 'Meeting and conference room with AV equipment',
            'description_hi': 'AV उपकरण के साथ बैठक और सम्मेलन कक्ष',
        },
        {
            'name_en': 'Garden Area',
            'name_hi': 'बगीचा',
            'capacity': 150,
            'price': 10000,
            'description_en': 'Open garden area for outdoor events and parties',
            'description_hi': 'बाहरी कार्यक्रमों और पार्टियों के लिए खुला बगीचा',
        },
    ]
    for hall_data in party_hall_defaults:
        PartyHall.objects.get_or_create(
            name_en=hall_data['name_en'],
            defaults=hall_data,
        )

    # ── Party Accessories ────────────────────────────────────────────────
    party_accessory_defaults = [
        {'name_en': 'Projector', 'name_hi': 'प्रोजेक्टर', 'price': 2000,
         'description_en': 'HD projector with screen', 'description_hi': 'स्क्रीन के साथ HD प्रोजेक्टर'},
        {'name_en': 'Sound System', 'name_hi': 'साउंड सिस्टम', 'price': 3000,
         'description_en': 'Professional sound system with speakers', 'description_hi': 'स्पीकर के साथ प्रोफेशनल साउंड सिस्टम'},
        {'name_en': 'DJ System', 'name_hi': 'DJ सिस्टम', 'price': 5000,
         'description_en': 'Full DJ setup with mixer and lights', 'description_hi': 'मिक्सर और लाइट के साथ पूर्ण DJ सेटअप'},
        {'name_en': 'Decoration', 'name_hi': 'सजावट', 'price': 4000,
         'description_en': 'Balloon and floral decoration', 'description_hi': 'गुब्बारे और फूलों की सजावट'},
        {'name_en': 'Lighting Setup', 'name_hi': 'लाइटिंग सेटअप', 'price': 2500,
         'description_en': 'Decorative and stage lighting', 'description_hi': 'सजावटी और मंच प्रकाश व्यवस्था'},
        {'name_en': 'Stage Setup', 'name_hi': 'मंच सेटअप', 'price': 3500,
         'description_en': 'Portable stage with backdrop', 'description_hi': 'बैकड्रॉप के साथ पोर्टेबल मंच'},
    ]
    for acc_data in party_accessory_defaults:
        PartyAccessory.objects.get_or_create(
            name_en=acc_data['name_en'],
            defaults=acc_data,
        )
