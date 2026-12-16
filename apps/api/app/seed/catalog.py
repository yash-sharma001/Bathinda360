"""Reference catalogue for SAMPLE departments and complaint categories.

These are illustrative for the demo. They are NOT the Municipal Corporation's official
department structure or service-level commitments, which must be supplied by the MC.
Keywords are in English, Punjabi (Gurmukhi), Hindi (Devanagari) and common romanised forms.
"""

DEPARTMENTS = [
    {"code": "SANITATION", "name": "Sanitation & Solid Waste Management", "name_pa": "ਸਫ਼ਾਈ ਅਤੇ ਠੋਸ ਕੂੜਾ ਪ੍ਰਬੰਧਨ", "name_hi": "स्वच्छता एवं ठोस अपशिष्ट प्रबंधन"},
    {"code": "ROADS", "name": "Roads & Buildings", "name_pa": "ਸੜਕਾਂ ਅਤੇ ਇਮਾਰਤਾਂ", "name_hi": "सड़क एवं भवन"},
    {"code": "WATER_SEWER", "name": "Water Supply & Sewerage", "name_pa": "ਜਲ ਸਪਲਾਈ ਅਤੇ ਸੀਵਰੇਜ", "name_hi": "जल आपूर्ति एवं सीवरेज"},
    {"code": "STREETLIGHT", "name": "Streetlights & Electrical", "name_pa": "ਸਟਰੀਟ ਲਾਈਟਾਂ ਅਤੇ ਬਿਜਲੀ", "name_hi": "स्ट्रीट लाइट एवं विद्युत"},
    {"code": "HEALTH", "name": "Public Health", "name_pa": "ਜਨ ਸਿਹਤ", "name_hi": "जन स्वास्थ्य"},
    {"code": "HORTICULTURE", "name": "Horticulture & Parks", "name_pa": "ਬਾਗਬਾਨੀ ਅਤੇ ਪਾਰਕ", "name_hi": "उद्यान एवं पार्क"},
    {"code": "ENFORCEMENT", "name": "Enforcement (Encroachment)", "name_pa": "ਕਬਜ਼ਾ ਹਟਾਊ ਸ਼ਾਖਾ", "name_hi": "अतिक्रमण निरोधक शाखा"},
]

# (code, name, name_pa, name_hi, department_code, default_priority, sla_hours, authority, keywords)
CATEGORIES = [
    ("GARBAGE_NOT_COLLECTED", "Garbage not collected", "ਕੂੜਾ ਨਹੀਂ ਚੁੱਕਿਆ", "कचरा नहीं उठाया गया", "SANITATION", "MEDIUM", 24, "MC",
     ["garbage not collected", "garbage not picked", "missed pickup", "no garbage collection", "door to door", "garbage vehicle did not come",
      "tipper not came", "kooda nahi", "kachra nahi uthaya", "ਕੂੜਾ ਨਹੀਂ", "ਕੂੜੇ ਵਾਲੀ ਗੱਡੀ", "कचरा नहीं उठा", "कूड़ा गाड़ी नहीं"]),
    ("GARBAGE_DUMP", "Garbage dump / overflowing bin", "ਕੂੜੇ ਦਾ ਢੇਰ", "कूड़े का ढेर", "SANITATION", "MEDIUM", 48, "MC",
     ["garbage", "trash", "waste", "dump", "dustbin", "bin overflowing", "kooda", "kachra", "litter", "ਕੂੜਾ", "ਕੂੜੇ", "ਢੇਰ", "कूड़ा", "कचरा", "गंदगी"]),
    ("STREET_SWEEPING", "Street not swept", "ਗਲੀ ਦੀ ਸਫ਼ਾਈ ਨਹੀਂ", "सड़क की सफाई नहीं", "SANITATION", "LOW", 48, "MC",
     ["sweeping", "not swept", "dirty street", "safai", "ਸਫ਼ਾਈ", "ਸਫਾਈ", "झाड़ू", "सफाई"]),
    ("DEAD_ANIMAL", "Dead animal removal", "ਮਰੇ ਜਾਨਵਰ ਨੂੰ ਹਟਾਉਣਾ", "मृत पशु हटाना", "SANITATION", "HIGH", 12, "MC",
     ["dead animal", "dead dog", "dead cow", "carcass", "ਮਰਿਆ", "मरा हुआ", "मृत पशु"]),
    ("POTHOLE", "Pothole", "ਸੜਕ ਵਿੱਚ ਟੋਆ", "सड़क में गड्ढा", "ROADS", "MEDIUM", 120, "MC",
     ["pothole", "potholes", "pit on road", "hole in road", "khadda", "ਟੋਆ", "ਟੋਏ", "गड्ढा", "गड्ढे"]),
    ("ROAD_DAMAGE", "Damaged road / footpath", "ਟੁੱਟੀ ਸੜਕ / ਫੁੱਟਪਾਥ", "टूटी सड़क / फुटपाथ", "ROADS", "MEDIUM", 168, "MC",
     ["road broken", "broken road", "damaged road", "road damage", "footpath", "pavement", "speed breaker", "~road", "~ਸੜਕ", "ਟੁੱਟੀ", "सड़क टूटी", "फुटपाथ"]),
    ("SEWER_BLOCKAGE", "Sewer blockage", "ਸੀਵਰ ਬੰਦ", "सीवर जाम", "WATER_SEWER", "HIGH", 24, "MC",
     ["sewer", "sewerage", "sewer blocked", "blockage", "choked", "manhole", "gutter", "ਸੀਵਰ", "ਸੀਵਰੇਜ", "ਗਟਰ", "सीवर", "सीवरेज", "गटर", "मैनहोल"]),
    ("SEWER_OVERFLOW", "Sewage overflow", "ਸੀਵਰੇਜ ਓਵਰਫਲੋ", "सीवरेज ओवरफ्लो", "WATER_SEWER", "HIGH", 12, "MC",
     ["overflow", "overflowing", "sewage on road", "dirty water on road", "ਓਵਰਫਲੋ", "ਗੰਦਾ ਪਾਣੀ", "ओवरफ्लो", "गंदा पानी सड़क"]),
    ("WATER_SUPPLY", "No / low water supply", "ਪਾਣੀ ਦੀ ਸਪਲਾਈ ਨਹੀਂ", "पानी की आपूर्ति नहीं", "WATER_SEWER", "HIGH", 24, "MC",
     ["no water", "water supply", "low pressure", "water not coming", "tap dry", "pipeline", "leakage", "pipe burst", "paani nahi",
      "ਪਾਣੀ ਨਹੀਂ", "ਪਾਣੀ ਦੀ ਸਪਲਾਈ", "ਪਾਈਪ", "पानी नहीं", "पानी की सप्लाई", "पाइप लीक"]),
    ("WATER_CONTAMINATION", "Contaminated drinking water", "ਗੰਦਾ ਪੀਣ ਵਾਲਾ ਪਾਣੀ", "दूषित पेयजल", "WATER_SEWER", "CRITICAL", 12, "MC",
     ["contaminated", "dirty drinking water", "smelly water", "muddy water", "yellow water", "ਦੂਸ਼ਿਤ", "ਬਦਬੂਦਾਰ ਪਾਣੀ", "दूषित", "गंदा पीने का पानी", "बदबूदार पानी"]),
    ("DRAIN_CLOGGED", "Clogged drain / nala", "ਨਾਲਾ ਬੰਦ", "नाला जाम", "WATER_SEWER", "MEDIUM", 48, "MC",
     ["drain", "nala", "nallah", "storm drain", "ਨਾਲਾ", "ਨਾਲੀ", "नाला", "नाली"]),
    ("WATERLOGGING", "Waterlogging", "ਪਾਣੀ ਭਰਨਾ", "जलभराव", "WATER_SEWER", "HIGH", 24, "MC",
     ["waterlogging", "water logging", "rain water", "~rain", "flooded", "water standing", "ਮੀਂਹ ਦਾ ਪਾਣੀ", "ਪਾਣੀ ਖੜ੍ਹਾ", "जलभराव", "बारिश का पानी"]),
    ("STREETLIGHT_FAULT", "Streetlight not working", "ਸਟਰੀਟ ਲਾਈਟ ਖ਼ਰਾਬ", "स्ट्रीट लाइट खराब", "STREETLIGHT", "MEDIUM", 72, "MC",
     ["streetlight", "street light", "light not working", "lights not working", "lights off", "pole light", "lamp", "dark street", "bulb", "ਸਟਰੀਟ ਲਾਈਟ", "ਲਾਈਟ", "ਬੱਤੀ", "स्ट्रीट लाइट", "बत्ती", "लाइट खराब"]),
    ("ELECTRIC_HAZARD", "Exposed wire / electrical hazard", "ਨੰਗੀਆਂ ਤਾਰਾਂ", "खुले तार", "STREETLIGHT", "CRITICAL", 6, "MC",
     ["exposed wire", "open wire", "live wire", "electric shock", "sparking", "current", "ਨੰਗੀ ਤਾਰ", "ਕਰੰਟ", "खुले तार", "करंट"]),
    ("STRAY_ANIMALS", "Stray animals", "ਅਵਾਰਾ ਪਸ਼ੂ", "आवारा पशु", "HEALTH", "MEDIUM", 72, "MC",
     ["stray", "stray dogs", "dog bite", "cattle", "cows on road", "monkey", "ਅਵਾਰਾ", "ਆਵਾਰਾ", "ਕੁੱਤੇ", "आवारा", "कुत्ते", "पशु"]),
    ("MOSQUITO_FOGGING", "Mosquitoes / fogging required", "ਮੱਛਰ / ਫੌਗਿੰਗ", "मच्छर / फॉगिंग", "HEALTH", "MEDIUM", 72, "MC",
     ["mosquito", "mosquitoes", "fogging", "dengue", "malaria", "larvae", "ਮੱਛਰ", "ਡੇਂਗੂ", "मच्छर", "डेंगू", "फॉगिंग"]),
    ("TREE_FALLEN", "Fallen / dangerous tree", "ਡਿੱਗਿਆ ਦਰੱਖਤ", "गिरा हुआ पेड़", "HORTICULTURE", "HIGH", 24, "MC",
     ["fallen tree", "tree fell", "tree branch", "dangerous tree", "tree cutting", "ਦਰੱਖਤ", "ਰੁੱਖ", "पेड़ गिरा", "पेड़"]),
    ("PARK_MAINTENANCE", "Park maintenance", "ਪਾਰਕ ਦੀ ਸਾਂਭ-ਸੰਭਾਲ", "पार्क रखरखाव", "HORTICULTURE", "LOW", 168, "MC",
     ["~park", "~garden", "park maintenance", "park not maintained", "swing broken", "swings broken", "grass not cut", "grass", "~ਪਾਰਕ", "~ਬਾਗ", "~पार्क", "~बगीचा", "ਪਾਰਕ ਦੀ ਸਫ਼ਾਈ", "पार्क की सफाई"]),
    ("ENCROACHMENT", "Encroachment", "ਨਾਜਾਇਜ਼ ਕਬਜ਼ਾ", "अतिक्रमण", "ENFORCEMENT", "MEDIUM", 168, "MC",
     ["encroachment", "illegal occupation", "illegal construction", "blocking road", "rehri", "kabza", "ਕਬਜ਼ਾ", "ਨਾਜਾਇਜ਼", "अतिक्रमण", "कब्जा", "अवैध निर्माण"]),
    ("BDA_AREA_ISSUE", "Issue in BDA-developed area (redirect to BDA)", "ਬੀਡੀਏ ਖੇਤਰ ਦਾ ਮਸਲਾ", "बीडीए क्षेत्र की समस्या", None, "LOW", 72, "BDA",
     ["bda", "bathinda development authority", "puda", "urban estate", "bda colony", "ਬੀਡੀਏ", "ਪੁੱਡਾ", "बीडीए", "पुडा"]),
    ("OTHER", "Other civic issue", "ਹੋਰ", "अन्य", None, "MEDIUM", 72, "MC", []),
]

# Words that raise urgency regardless of category.
URGENCY_TERMS = {
    "CRITICAL": ["electric shock", "live wire", "child fell", "accident", "injured", "fire", "collapse", "ਕਰੰਟ", "ਹਾਦਸਾ", "करंट", "हादसा", "दुर्घटना"],
    "HIGH": ["urgent", "emergency", "danger", "dangerous", "since a week", "for days", "school", "hospital", "elderly", "smell", "disease",
             "ਜ਼ਰੂਰੀ", "ਖ਼ਤਰਾ", "ਖਤਰਨਾਕ", "जरूरी", "तुरंत", "खतरा", "खतरनाक", "बीमारी"],
}
