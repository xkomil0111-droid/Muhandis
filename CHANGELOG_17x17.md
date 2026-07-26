# 17x17 Stiker Funksiyasi - O'zgarishlar

## Sana: 2026-07-26

## Qo'shilgan Xususiyatlar

### 1. Stiker Turini Tanlash Dialogi
- Zakaz yuklab olishda yangi dialog oynasi qo'shildi
- Foydalanuvchi "Qaysi stikerga yuklab olmoqchisiz?" degan savolga javob beradi
- Ikki variant mavjud:
  - **20 x 20** (ko'k tugma)
  - **17 x 17** (yashil tugma)

### 2. Material Hisoblash
- Ikkala stiker uchun ham bir xil formula:
  - **13000 kod = 1 ribbon (30x300 S20)**
- Misol:
  - 26000 kod → 2 ta ribbon
  - 13000 kod → 1 ta ribbon
  - 6500 kod → 0.5 ta ribbon

### 3. Yangilangan Funksiyalar

#### `ask_sticker_type()`
- Yangi funksiya - stiker turini tanlash dialogi
- Qaytaradi: `(sticker_name, ribbon_name, ribbon_ratio)` yoki `None`

#### `on_order_double_clicked_download()`
- Endi stiker turini so'raydi
- Tanlangan stikerga qarab material hisoblaydi

#### `download_selected_orders()`
- Bir nechta zakazni yuklab olishda ham stiker tanlash
- Umumiy material sarfini ko'rsatadi

#### `save_material_usage()`
- Dinamik stiker nomi bilan ishlaydi
- Faqat "20 x 20" emas, balki "17 x 17" uchun ham ishlaydi

#### `subtract_material_usage()`
- Admin test funksiyasi uchun yangilandi
- Endi har ikkala stiker turini qo'llab-quvvatlaydi

#### `add_test_usage()`
- Admin test/sinov funksiyasi
- Endi stiker turini tanlash mumkin

## Ishlatish

### Zakaz Yuklab Olish (Bitta)
1. Zakazni ikki marta bosing
2. "Qaysi stikerga yuklab olmoqchisiz?" dialogi ochiladi
3. **20 x 20** yoki **17 x 17** tanlang
4. Material sarfi ko'rsatiladi:
   ```
   Sarf qilinadigan material:
   • Stiker (17 x 17): 13,000 ta
   • Ribbon (30x300 S20): ~1 ta
   
   Ushbu zakazni yuklab olishni tasdiqlaysizmi?
   ```
5. "Ha" tugmasini bosing

### Zakaz Yuklab Olish (Bir nechta)
1. Kerakli zakazlarni chekbox bilan belgilang
2. "Yuklab olish" tugmasini bosing
3. Stiker turini tanlang
4. Umumiy material sarfi ko'rsatiladi
5. Tasdiqlang

### Admin Test Funksiyasi
1. Materiallar bo'limiga o'ting
2. "Test uchun olib tashlangan stiker" maydoniga son kiriting
3. "Sarfdan ayirish" tugmasini bosing
4. Stiker turini tanlang
5. Sarflangan miqdordan ayiriladi

## Texnik Tafsilotlar

### Stiker Konfiguratsiyasi
```python
# 20 x 20 stiker
sticker_name = "20 x 20"
ribbon_name = "30x300 S20"
ribbon_ratio = 13000  # 13000 kod = 1 ribbon

# 17 x 17 stiker
sticker_name = "17 x 17"
ribbon_name = "30x300 S20"
ribbon_ratio = 13000  # 13000 kod = 1 ribbon
```

### Material Hisoblash Formulasi
```python
required_ribbon = round(quantity / float(ribbon_ratio), 2)
```

### Bazaga Yozish
```python
# Stiker sarfini yangilash
UPDATE ribbons SET spent = spent + ? WHERE name = ?

# Ribbon sarfini yangilash
UPDATE ribbons SET spent = spent + ? WHERE name = ?
```

## Muhim Eslatmalar

1. **Ikkala stiker ham bir xil ribbon ishlatadi**: 30x300 S20
2. **Formula bir xil**: 13000 kod = 1 ribbon
3. **Bazada "17 x 17" yozuvi bo'lishi kerak**: `ribbons` jadvalida
4. **Admin test funksiyasi** ham yangilandi

## Kelajakda Qo'shish Mumkin

- Boshqa stiker o'lchamlari (masalan: 15x15, 25x25)
- Har bir stiker uchun alohida ribbon formulasi
- Stiker va ribbon kombinatsiyalarini saqlash
- Material sarfini eksport qilish (Excel, PDF)

## Muammolar va Yechimlar

### Agar "17 x 17" bazada bo'lmasa:
```sql
INSERT INTO ribbons (name, description, spent, m_type, unit) 
VALUES ('17 x 17', 'Stiker 17x17 mm', 0, 'stiker', 'dona');
```

### Material hisoblanmasa:
- Bazada `ribbons` jadvalini tekshiring
- `name` ustunida to'g'ri yozuv borligini tekshiring: "17 x 17" (bo'sh joy bilan)

## Versiya
- **Branch**: `arena/019f9ec1-muhandis`
- **Commit**: 17x17 stiker funksiyasi qo'shildi
- **O'zgarishlar**: 96 qator qo'shildi, 14 qator o'chirildi
