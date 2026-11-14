import requests
import pandas as pd
import json
import time

# NASA PSI Genel Arama / İnceleme API Uç Noktası
BASE_API_URL = "https://psi.nasa.gov/api/investigations"

# Flame in Freefall için kritik anahtar kelimeler ve PSI kodları
TARGET_EXPERIMENTS = ["SAFFIRE", "BASS", "FLEX", "ACME", "SPICE", "SOFIE", "SAME"]

def fetch_combustion_investigations():
    all_records = []
    headers = {
        "User-Agent": "NASA-SpaceApps-2026-FlameInFreefall/1.0",
        "Accept": "application/json"
    }

    print("NASA PSI veritabanından Yanma Bilimi (Combustion Science) deneyleri çekiliyor...")

    for keyword in TARGET_EXPERIMENTS:
        params = {
            "search": keyword,
            "discipline": "Combustion Science"
        }
        try:
            response = requests.get(BASE_API_URL, params=params, headers=headers, timeout=15)
            
            # Eğer API doğrudan JSON döndürüyorsa ayrıştır
            if response.status_code == 200:
                data = response.json()
                items = data if isinstance(data, list) else data.get("results", data.get("data", []))
                
                for item in items:
                    psi_id = item.get("psi_id") or item.get("id") or f"PSI-{keyword}"
                    title = item.get("title", "Bilinmeyen Deney")
                    summary = item.get("description") or item.get("abstract", "")
                    
                    all_records.append({
                        "PSI_ID": psi_id,
                        "Kategori_Etiketi": keyword,
                        "Deney_Basligi": title,
                        "Ozet": summary.strip().replace("\n", " "),
                        "Portal_Linki": f"https://psi.nasa.gov/investigations/{str(psi_id).lower()}"
                    })
                print(f"[BAŞARILI] '{keyword}' için {len(items)} kayıt bulundu.")
            else:
                print(f"[UYARI] '{keyword}' sorgusu HTTP {response.status_code} döndürdü.")
                
        except Exception as e:
            print(f"[HATA] '{keyword}' çekilirken bağlantı sorunu: {e}")
            
        time.sleep(0.5) # Sunucuyu yormamak için kısa bekleme

    # Tekrar eden kayıtları temizle ve kaydet
    df_meta = pd.DataFrame(all_records).drop_duplicates(subset=["PSI_ID"])
    df_meta.to_csv("psi_experiments_metadata.csv", index=False, encoding="utf-8-sig")
    print(f"\nToplam {len(df_meta)} benzersiz deney meta verisi 'psi_experiments_metadata.csv' dosyasına kaydedildi.")
    return df_meta

if __name__ == "__main__":
    fetch_combustion_investigations()