import pandas as pd
import os
import sys
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, CommandHandler, ContextTypes, filters
from flask import Flask
from threading import Thread

# ================== GÜVENLİK VE AYARLAR ==================

# Token'ı kodun içine yazmıyoruz! Sunucunun kasasından (Environment Variable) çekiyoruz.
TOKEN = os.getenv("TELEGRAM_TOKEN")

# Eğer Token yoksa (bazen unutulabilir) botu durdurup uyarı verelim
if not TOKEN:
    print("HATA: Token bulunamadı! Render'da Environment Variables kısmına 'TELEGRAM_TOKEN' ekledin mi?")
    sys.exit()

EXCEL_YOLU = "baz_istasyonlari.xlsx"

# ================== FLASK (7/24 AKTİFLİK İÇİN) ==================
# Render botu kapatmasın diye sahte bir web sunucusu
app = Flask('')

@app.route('/')
def home():
    return "Bot aktif ve calisiyor!"

def run():
    app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run)
    t.start()

# ================== EXCEL İŞLEMLERİ ==================

df = pd.DataFrame() # Başlangıçta boş olsun
try:
    df = pd.read_excel(EXCEL_YOLU)
    print("✅ Excel dosyası başarıyla yüklendi.")
except FileNotFoundError:
    print("❌ HATA: Excel dosyası bulunamadı! Dosyanın GitHub'a yüklendiğinden emin ol.")

# 1️⃣ Kolonları normalize et
def norm(s):
    return (
        str(s).strip()
        .upper()
        .replace("İ", "I")
        .replace("Ş", "S")
        .replace("Ğ", "G")
        .replace("Ç", "C")
        .replace("Ö", "O")
        .replace("Ü", "U")
        .replace(" ", "_")
    )

if not df.empty:
    df.columns = [norm(c) for c in df.columns]

# 2️⃣ Otomatik kolon bulma
def col_bul(*olasi):
    if df.empty: return None
    for o in olasi:
        o = norm(o)
        for c in df.columns:
            if o in c:
                return c
    return None

COL_IL   = col_bul("IL")
COL_ILCE = col_bul("ILCE", "ILCESI")
COL_IST  = col_bul("ISMI", "ISTASYON")
COL_SOR  = col_bul("SORUMLU")
COL_NUM  = col_bul("IRTIBAT", "NUMARA")
COL_IC   = col_bul("IC")
COL_KUL  = col_bul("KULLANICI")
COL_SIF  = col_bul("SIFRE")
COL_OP   = col_bul("OPERATOR")

# 3️⃣ Metin kolonlarını normalize et
if not df.empty:
    for c in [COL_IL, COL_ILCE, COL_IST]:
        if c:
            df[c] = df[c].astype(str).str.upper().str.strip()

# ================== MESAJ FORMATI ==================

def detay(row):
    def g(col):
        return row[col] if col and col in row else "-"

    return (
        f"📡 *İstasyon:* {g(COL_IST)}\n"
        f"📍 *İl / İlçe:* {g(COL_IL)} / {g(COL_ILCE)}\n"
        f"👤 *Sorumlu:* {g(COL_SOR)}\n"
        f"📞 *İrtibat:* {g(COL_NUM)}\n"
        f"☎️ *İç Numara:* {g(COL_IC)}\n"
        f"👤 *Kullanıcı:* {g(COL_KUL)}\n"
        f"🔐 *Şifre:* {g(COL_SIF)}\n"
        f"📡 *Operatör:* {g(COL_OP)}"
    )

# ================== TELEGRAM HANDLERS ==================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 *Baz İstasyon Botu*\n\n"
        "🔎 Arama örnekleri:\n"
        "• `TBASE26`\n"
        "• `Adana`\n"
        "• `Adana Merkez`",
        parse_mode="Markdown"
    )

async def arama(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if df.empty:
        await update.message.reply_text("❌ Veritabanı yüklenemedi, işlem yapılamıyor.")
        return

    text = update.message.text.upper().strip()
    parts = text.split()
    sonuc = pd.DataFrame()

    # İl + İlçe
    if len(parts) >= 2 and COL_IL and COL_ILCE:
        il = parts[0]
        ilce = " ".join(parts[1:])
        sonuc = df[(df[COL_IL] == il) & (df[COL_ILCE] == ilce)]

    # Sadece İl
    if sonuc.empty and len(parts) == 1 and COL_IL:
        sonuc = df[df[COL_IL] == parts[0]]

    # İstasyon
    if sonuc.empty and COL_IST:
        sonuc = df[df[COL_IST].str.contains(text, na=False)]

    if sonuc.empty:
        await update.message.reply_text("❌ Sonuç bulunamadı")
        return

    # Tek sonuç
    if len(sonuc) == 1:
        await update.message.reply_text(detay(sonuc.iloc[0]), parse_mode="Markdown")
        return

    # Çoklu sonuç (İlk 15)
    mesaj = f"📋 *{len(sonuc)} adet sonuç bulundu:*\n\n"
    limit = 15
    for i, (_, row) in enumerate(sonuc.head(limit).iterrows(), start=1):
        mesaj += f"{i}. {row[COL_IST]} ({row[COL_IL]}/{row[COL_ILCE]})\n"
    
    if len(sonuc) > limit:
        mesaj += f"\n... ve {len(sonuc) - limit} sonuç daha."

    await update.message.reply_text(mesaj, parse_mode="Markdown")

# ================== BAŞLATMA ==================

if __name__ == "__main__":
    keep_alive() # Web sunucusunu başlat
    app_telegram = ApplicationBuilder().token(TOKEN).build()
    app_telegram.add_handler(CommandHandler("start", start))
    app_telegram.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, arama))
    print("🤖 Bot başlatılıyor...")
    app_telegram.run_polling()