import os
import glob
import pandas as pd
import numpy as np

RAW_DATA_DIR = "./raw_psi_data"
OUTPUT_FILE = "master_combustion_dataset.csv"

# Farklı deney dosyalarındaki dağınık sütun isimlerini ortak şemaya eşleyen sözlük
COLUMN_MAPPING = {
    # Deney / Numune Bilgisi
    "sample_id": "Numune_ID", "test_id": "Numune_ID", "run_id": "Numune_ID",
    "fuel": "Yakit_Turu", "material": "Yakit_Turu", "fuel_type": "Yakit_Turu",
    "phase": "Yakit_Fazi", # Solid, Liquid, Gas
    
    # Ortam Koşulları (SI Standartlarına Çevrilecek)
    "o2": "Oksijen_Yuzdesi", "o2_pct": "Oksijen_Yuzdesi", "o2_conc": "Oksijen_Yuzdesi", "o2_mol_frac": "Oksijen_Mol_Kesri",
    "pressure": "Basinc_kPa", "press_kpa": "Basinc_kPa", "p_atm": "Basinc_atm",
    "flow_vel": "Hava_Akis_Hizi_cms", "v_air": "Hava_Akis_Hizi_cms", "velocity_mms": "Hava_Akis_Hizi_mms",
    
    # Yanma ve Sönme Çıktıları
    "spread_rate": "Alev_Yayilim_Hizi_mms", "vf_mms": "Alev_Yayilim_Hizi_mms",
    "extinguished": "Sonme_Durumu", "extinction": "Sonme_Durumu", "burned": "Sonme_Durumu",
    "max_temp": "Maks_Sicaklik_K", "t_max_c": "Maks_Sicaklik_C"
}

def standardize_units(df):
    """Farklı birimleri ortak SI/mühendislik birimlerine dönüştürür."""
    # 1. Oksijen Mol Kesrini (0.21) Yüzdeye (%21.0) çevir
    if "Oksijen_Mol_Kesri" in df.columns and "Oksijen_Yuzdesi" not in df.columns:
        df["Oksijen_Yuzdesi"] = df["Oksijen_Mol_Kesri"] * 100.0

    # 2. Basıncı atm'den kPa'ya çevir (1 atm = 101.325 kPa)
    if "Basinc_atm" in df.columns and "Basinc_kPa" not in df.columns:
        df["Basinc_kPa"] = df["Basinc_atm"] * 101.325

    # 3. Hava akış hızını mm/s'den cm/s'ye çevir
    if "Hava_Akis_Hizi_mms" in df.columns and "Hava_Akis_Hizi_cms" not in df.columns:
        df["Hava_Akis_Hizi_cms"] = df["Hava_Akis_Hizi_mms"] / 10.0

    # 4. Sıcaklığı Celsius'tan Kelvin'e çevir
    if "Maks_Sicaklik_C" in df.columns and "Maks_Sicaklik_K" not in df.columns:
        df["Maks_Sicaklik_K"] = df["Maks_Sicaklik_C"] + 273.15

    # 5. Sönme durumunu standart Boolean/Metin formatına getir (Söndü / Yandı)
    if "Sonme_Durumu" in df.columns:
        df["Sonme_Durumu"] = df["Sonme_Durumu"].astype(str).str.lower().map({
            "1": "Söndü", "true": "Söndü", "yes": "Söndü", "extinguished": "Söndü",
            "0": "Yanmaya Devam Etti", "false": "Yanmaya Devam Etti", "no": "Yanmaya Devam Etti"
        }).fillna("Bilinmiyor")

    return df

def calculate_fire_risk_score(row):
    """
    Flame in Freefall panosu için 1-10 arası 'Yangın Risk Skoru' üretir.
    Mantık: Düşük oksijen ve düşük hava akışında bile sönmeyen ve hızlı yayılan alev en yüksek risktir.
    """
    score = 5.0 # Başlangıç baz puanı

    # Eğer yangın kendiliğinden sönmediyse risk ciddi oranda artar
    if row.get("Sonme_Durumu") == "Yanmaya Devam Etti":
        score += 2.5
    elif row.get("Sonme_Durumu") == "Söndü":
        score -= 2.0

    # Oksijen eşiği: %21 (Dünya atmosferi) veya altında yanabiliyorsa çok tehlikelidir
    o2 = row.get("Oksijen_Yuzdesi", np.nan)
    if pd.notna(o2):
        if o2 <= 21.0 and row.get("Sonme_Durumu") == "Yanmaya Devam Etti":
            score += 1.5
        elif o2 > 30.0: # Artemis/Keşif atmosferi yüksek riski
            score += 1.0

    # Alev yayılım hızı (mm/s) katkısı
    spread = row.get("Alev_Yayilim_Hizi_mms", np.nan)
    if pd.notna(spread):
        if spread > 10.0:
            score += 1.5
        elif spread > 3.0:
            score += 0.5

    # Skoru 1.0 ile 10.0 arasına sabitle
    return round(float(np.clip(score, 1.0, 10.0)), 1)

def assign_mission_profile(row):
    """Basınç ve Oksijen değerine göre hangi uzay görevine benzediğini etiketler."""
    o2 = row.get("Oksijen_Yuzdesi", np.nan)
    p = row.get("Basinc_kPa", np.nan)
    
    if pd.isna(o2) or pd.isna(p):
        return "Genel Laboratuvar Koşulu"
    if 95 <= p <= 105 and 20 <= o2 <= 22:
        return "ISS Kabin Atmosferi (101 kPa, %21 O2)"
    elif 50 <= p <= 65 and 30 <= o2 <= 36:
        return "Artemis / Ay Üssü Keşif Atmosferi (56.5 kPa, %34 O2)"
    elif o2 < 20:
        return "Düşük Oksijenli Yangın Bastırma Ortamı"
    else:
        return "Özel Test Atmosferi"

def process_all_files():
    os.makedirs(RAW_DATA_DIR, exist_ok=True)
    files = glob.glob(os.path.join(RAW_DATA_DIR, "*.*"))
    
    if not files:
        print(f"'{RAW_DATA_DIR}' klasöründe dosya bulunamadı. Örnek test verisi oluşturuluyor...")
        # Kodun çalışmasını hemen test edebilmeniz için örnek bir veri seti
        sample_df = pd.DataFrame([
            {"Deney_Kaynagi": "BASS-II (PSI-26)", "Numune_ID": "PMMA-01", "Yakit_Turu": "PMMA (Akrilik)", "Yakit_Fazi": "Katı", "Oksijen_Yuzdesi": 21.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 5.0, "Alev_Yayilim_Hizi_mms": 4.2, "Sonme_Durumu": "Yanmaya Devam Etti", "Maks_Sicaklik_K": 1150},
            {"Deney_Kaynagi": "SAFFIRE-I (PSI-98)", "Numune_ID": "SIBAL-01", "Yakit_Turu": "Pamuk-Fiberglas Kumaş", "Yakit_Fazi": "Katı", "Oksijen_Yuzdesi": 21.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 20.0, "Alev_Yayilim_Hizi_mms": 12.5, "Sonme_Durumu": "Yanmaya Devam Etti", "Maks_Sicaklik_K": 1320},
            {"Deney_Kaynagi": "FLEX-2 (PSI-117)", "Numune_ID": "HEP-04", "Yakit_Turu": "n-Heptan Damlacığı", "Yakit_Fazi": "Sıvı", "Oksijen_Yuzdesi": 18.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 0.0, "Alev_Yayilim_Hizi_mms": 0.0, "Sonme_Durumu": "Söndü", "Maks_Sicaklik_K": 780},
            {"Deney_Kaynagi": "SOFIE-GEL", "Numune_ID": "ART-09", "Yakit_Turu": "Nomex Kablo Yalıtımı", "Yakit_Fazi": "Katı", "Oksijen_Yuzdesi": 34.0, "Basinc_kPa": 56.5, "Hava_Akis_Hizi_cms": 8.0, "Alev_Yayilim_Hizi_mms": 15.8, "Sonme_Durumu": "Yanmaya Devam Etti", "Maks_Sicaklik_K": 1480}
        ])
        combined_df = sample_df
    else:
        dataframes = []
        for file_path in files:
            ext = os.path.splitext(file_path)[1].lower()
            try:
                if ext == ".csv":
                    df = pd.read_csv(file_path)
                elif ext in [".xlsx", ".xls"]:
                    df = pd.read_excel(file_path)
                else:
                    continue
                
                # Sütun isimlerini küçük harfe çevirip boşlukları temizle ve eşleştir
                df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
                df = df.rename(columns=COLUMN_MAPPING)
                df["Deney_Kaynagi"] = os.path.basename(file_path)
                
                df = standardize_units(df)
                dataframes.append(df)
                print(f"[İŞLENDİ] {os.path.basename(file_path)} ({len(df)} satır)")
            except Exception as e:
                print(f"[HATA] {file_path} okunamadı: {e}")
                
        combined_df = pd.concat(dataframes, ignore_index=True)

    # Ortak şemadaki temel sütunları seç ve eksik olanları NaN olarak ekle
    standard_columns = [
        "Deney_Kaynagi", "Numune_ID", "Yakit_Turu", "Yakit_Fazi",
        "Oksijen_Yuzdesi", "Basinc_kPa", "Hava_Akis_Hizi_cms",
        "Alev_Yayilim_Hizi_mms", "Sonme_Durumu", "Maks_Sicaklik_K"
    ]
    for col in standard_columns:
        if col not in combined_df.columns:
            combined_df[col] = np.nan

    combined_df = combined_df[standard_columns].copy()

    # Yapay Zekâ ve Pano Zenginleştirmeleri (Risk Skoru & Görev Profili)
    combined_df["Yangin_Risk_Skoru"] = combined_df.apply(calculate_fire_risk_score, axis=1)
    combined_df["Gorev_Profili"] = combined_df.apply(assign_mission_profile, axis=1)

    combined_df.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")
    print(f"\nStandartlaştırılmış ana veri seti '{OUTPUT_FILE}' olarak kaydedildi!")
    print(combined_df[["Deney_Kaynagi", "Yakit_Turu", "Oksijen_Yuzdesi", "Sonme_Durumu", "Yangin_Risk_Skoru", "Gorev_Profili"]])

if __name__ == "__main__":
    process_all_files()