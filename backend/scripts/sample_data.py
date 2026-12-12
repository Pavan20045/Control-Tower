LOCATIONS = [
    ("BOM", "Mumbai DC", "Asia/Kolkata"),
    ("DEL", "Delhi DC", "Asia/Kolkata"),
    ("BLR", "Bengaluru DC", "Asia/Kolkata"),
]

# (sku_num, name, uom, lead_time_days, (bom_qty, del_qty, blr_qty))
SKUS = [
    (1001, "Wireless Mouse", "each", 7, (50, 30, 0)),
    (1002, "Mechanical Keyboard", "each", 10, (20, 0, 15)),
    (1003, "USB-C Hub", "each", 7, (100, 40, 60)),
    (1004, "27in Monitor", "each", 14, (10, 0, 0)),
    (1005, "Laptop Stand", "each", 5, (0, 80, 25)),
    (1006, "Webcam HD", "each", 7, (15, 15, 0)),
    (1007, "Noise-Cancel Headset", "each", 10, (5, 0, 0)),
    (1008, "Docking Station", "each", 14, (0, 0, 12)),
    (1009, "Ethernet Cable 5m", "box", 3, (200, 150, 100)),
    (1010, "Power Strip", "each", 5, (60, 0, 40)),
    (1011, "Label Printer", "each", 21, (4, 0, 0)),
    (1012, "Thermal Labels", "roll", 3, (300, 120, 0)),
    (1013, "Barcode Scanner", "each", 14, (0, 8, 0)),
    (1014, "Shipping Carton", "case", 3, (500, 300, 200)),
    (1015, "Pallet Wrap", "roll", 3, (80, 0, 20)),
]

# (code, sku_num, loc_code, qty, eta_offset_days, in_transit)
RECEIPTS = [
    ("R-101", 1004, "BOM", 40, 5, True),
    ("R-102", 1008, "DEL", 30, 6, False),
    ("R-103", 1007, "BOM", 25, 8, False),
    ("R-104", 1013, "DEL", 20, -3, True),
]

# (order_number, customer, priority, req_offset_days_or_None, lines, confirm, order_pref_loc)
# lines: list of (sku_num, qty, line_pref_loc_or_None)
ORDERS = [
    ("O-1001", "Acme Retail", "MED", 7, [(1001, 10, None), (1003, 20, None)], True, None),
    ("O-1002", "Globex Corp", "LOW", 10, [(1009, 50, None)], True, None),
    ("O-1003", "Initech", "MED", 5, [(1014, 100, None), (1015, 10, None)], True, None),
    ("O-1004", "Umbrella Logistics", "HIGH", 3, [(1012, 60, None)], True, None),
    ("O-1005", "Wayne Enterprises", "MED", 4, [(1010, 20, None), (1005, 10, None)], True, None),
    ("O-1006", "Stark Industries", "LOW", None, [(1009, 30, None)], True, None),
    ("O-1007", "Hooli", "MED", None, [(1003, 15, None)], True, None),
    ("O-1008", "Vandelay Imports", "LOW", None, [(1009, 80, None)], True, None),
    ("O-1009", "Wonka Supplies", "MED", 8, [(1005, 30, None), (1003, 10, None)], True, None),
    ("O-1010", "Cyberdyne", "LOW", None, [(1014, 200, None), (1012, 40, None)], True, None),
    ("O-1011", "Pied Piper", "HIGH", 4, [(1002, 5, None)], True, None),
    ("O-2001", "Pied Piper", "MED", 2, [(1004, 6, None)], True, None),
    ("O-2002", "Vandelay Imports", "HIGH", 2, [(1004, 6, None)], True, None),
    ("O-2003", "Wonka Supplies", "MED", 9, [(1004, 8, None)], True, None),
    ("O-2004", "Cyberdyne", "LOW", 20, [(1004, 35, None)], True, None),
    ("O-3001", "Soylent Foods", "MED", None, [(1011, 3, None)], True, None),
    ("O-3002", "Acme Retail", "MED", None, [(1011, 3, None)], True, None),
    ("O-4001", "Wayne Enterprises", "HIGH", 14, [(1007, 4, None)], True, None),
    ("O-4002", "Globex Corp", "MED", 14, [(1007, 4, None)], True, None),
    ("O-4003", "Hooli", "HIGH", 6, [(1007, 12, None)], True, None),
    ("O-5001", "Pied Piper", "MED", 10, [(1008, 20, None)], True, None),
    ("O-5002", "Vandelay Imports", "LOW", None, [(1008, 5, "BLR")], True, None),
    ("O-6001", "Cyberdyne", "MED", 5, [(1013, 15, None)], True, None),
    ("O-7001", "Initech", "MED", 3, [(1002, 25, None)], True, None),
    ("O-8001", "Stark Industries", "HIGH", 5, [(1006, 40, None)], True, None),
    ("O-9001", "Hooli", "LOW", None, [(1003, 10, None)], False, None),
    ("O-9002", "Umbrella Logistics", "MED", 12, [(1004, 50, None)], False, None),
    ("O-9003", "Soylent Foods", "HIGH", None, [(1006, 5, None), (1010, 5, None)], False, "DEL"),
]


# (regional code suffix, fictional company, reserved email domain, (SKU number, lead days))
SUPPLIERS = (
    ("BOM-01", "Harborvia Display Distribution", "harborvia", ((1004, 10), (1008, 12))),
    ("BOM-02", "Konkan Crest Power Components", "konkancrest", ((1009, 4), (1010, 5))),
    ("BOM-03", "Dockmere Peripherals", "dockmere", ((1001, 6), (1003, 7), (1006, 8))),
    ("BOM-04", "WestQuay Protective Packaging", "westquay", ((1014, 3), (1015, 4))),
    ("DEL-01", "Aravex Input Devices", "aravex", ((1001, 5), (1002, 8), (1005, 4))),
    ("DEL-02", "Yamuna Crest Auto-ID Supply", "yamunacrest", ((1011, 16), (1012, 5), (1013, 12))),
    (
        "DEL-03",
        "Northline Signal & Power Supply",
        "northlinesignal",
        ((1009, 3), (1010, 5), (1003, 8)),
    ),
    ("DEL-04", "Kesargate Carton & Wrap", "kesargate", ((1012, 4), (1014, 3), (1015, 3))),
    ("BLR-01", "NandiArc Workspace Electronics", "nandiarc", ((1003, 6), (1004, 12), (1008, 10))),
    ("BLR-02", "Deccan Veil Audio & Imaging", "deccanveil", ((1006, 6), (1007, 9))),
    ("BLR-03", "Cubbon Rise Workspace Hardware", "cubbonrise", ((1002, 8), (1005, 4), (1001, 6))),
    ("BLR-04", "Kaveri Grid Label & Scan", "kaverigrid", ((1011, 18), (1012, 4), (1013, 11))),
)
