import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import os

# Sayfa yapılandırması
st.set_page_config(page_title="Flame in Freefall | NASA PSI Dashboard", layout="wide", page_icon="🔥")

st.title("🔥 Flame in Freefall: Mikro Yerçekimi Yangın Güvenliği Panosu")
st.markdown("NASA PSI yanma verilerini **Görev Profilleri (ISS vs. Artemis)** ve **Yangın Risk Skorları** üzerinden analiz edin.")

# Veriyi yükle (Dosya yoksa örnek veri oluşturur)
DATA_FILE = "master_combustion_dataset.csv"
if os.path.exists(DATA_FILE):
    df = pd.read_csv(DATA_FILE)
else:
    st.warning("⚠️ 'master_combustion_dataset.csv' bulunamadı, simülasyon verisi yükleniyor...")
    df = pd.DataFrame([
        {"Deney_Kaynagi": "BASS-II (PSI-26)", "Numune_ID": "PMMA-01", "Yakit_Turu": "PMMA (Akrilik)", "Yakit_Fazi": "Katı", "Oksijen_Yuzdesi": 21.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 5.0, "Alev_Yayilim_Hizi_mms": 4.2, "Sonme_Durumu": "Yanmaya Devam Etti", "Maks_Sicaklik_K": 1150, "Yangin_Risk_Skoru": 9.0, "Gorev_Profili": "ISS Kabin Atmosferi (101 kPa, %21 O2)"},
        {"Deney_Kaynagi": "SAFFIRE-I (PSI-98)", "Numune_ID": "SIBAL-01", "Yakit_Turu": "Pamuk-Fiberglas", "Yakit_Fazi": "Katı", "Oksijen_Yuzdesi": 21.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 20.0, "Alev_Yayilim_Hizi_mms": 12.5, "Sonme_Durumu": "Yanmaya Devam Etti", "Maks_Sicaklik_K": 1320, "Yangin_Risk_Skoru": 10.0, "Gorev_Profili": "ISS Kabin Atmosferi (101 kPa, %21 O2)"},
        {"Deney_Kaynagi": "FLEX-2 (PSI-117)", "Numune_ID": "HEP-04", "Yakit_Turu": "n-Heptan Damlacığı", "Yakit_Fazi": "Sıvı", "Oksijen_Yuzdesi": 18.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 0.0, "Alev_Yayilim_Hizi_mms": 0.0, "Sonme_Durumu": "Söndü", "Maks_Sicaklik_K": 780, "Yangin_Risk_Skoru": 3.0, "Gorev_Profili": "Düşük Oksijenli Yangın Bastırma Ortamı"},
        {"Deney_Kaynagi": "SOFIE-GEL", "Numune_ID": "ART-09", "Yakit_Turu": "Nomex Kablo Yalıtımı", "Yakit_Fazi": "Katı", "Oksijen_Yuzdesi": 34.0, "Basinc_kPa": 56.5, "Hava_Akis_Hizi_cms": 8.0, "Alev_Yayilim_Hizi_mms": 15.8, "Sonme_Durumu": "Yanmaya Devam Etti", "Maks_Sicaklik_K": 1480, "Yangin_Risk_Skoru": 10.0, "Gorev_Profili": "Artemis / Ay Üssü Keşif Atmosferi (56.5 kPa, %34 O2)"},
        {"Deney_Kaynagi": "BASS (PSI-25)", "Numune_ID": "NOM-02", "Yakit_Turu": "Nomex Kumaş", "Yakit_Fazi": "Katı", "Oksijen_Yuzdesi": 21.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 2.0, "Alev_Yayilim_Hizi_mms": 0.0, "Sonme_Durumu": "Söndü", "Maks_Sicaklik_K": 650, "Yangin_Risk_Skoru": 3.0, "Gorev_Profili": "ISS Kabin Atmosferi (101 kPa, %21 O2)"}
    ])

# --- SOL MENÜ: GÖREV VE FİLTRELEME ---
st.sidebar.header("🚀 Görev & Ortam Filtreleri")
selected_mission = st.sidebar.multiselect(
    "Uzay Görevi Atmosferi Seçin:",
    options=df["Gorev_Profili"].unique(),
    default=df["Gorev_Profili"].unique()
)
selected_phase = st.sidebar.multiselect(
    "Yakıt Fazı:",
    options=df["Yakit_Fazi"].dropna().unique(),
    default=df["Yakit_Fazi"].dropna().unique()
)

filtered_df = df[(df["Gorev_Profili"].isin(selected_mission)) & (df["Yakit_Fazi"].isin(selected_phase))]

# --- ÜST METRİK KARTLARI ---
col1, col2, col3, col4 = st.columns(4)
col1.metric("Toplam Deney Kaydı", len(filtered_df))
col2.metric("Ortalama Yangın Riski", f"{filtered_df['Yangin_Risk_Skoru'].mean():.1f} / 10")
col3.metric("Kritik Tehlike (Skor ≥ 8)", len(filtered_df[filtered_df["Yangin_Risk_Skoru"] >= 8.0]))
col4.metric("Maks. Alev Yayılımı", f"{filtered_df['Alev_Yayilim_Hizi_mms'].max():.1f} mm/s")

st.divider()

# --- ANA GRAFİKLER ---
left_chart, right_chart = st.columns([3, 2])

with left_chart:
    st.subheader("1. Mikro Yerçekimi Yanma Rejim Haritası (Flammability Map)")
    st.caption("Hava akış hızı ve oksijen oranına göre alevin sönme veya yayılma sınırları (Balon boyutu = Alev Yayılım Hızı)")
    
    fig_scatter = px.scatter(
        filtered_df,
        x="Hava_Akis_Hizi_cms",
        y="Oksijen_Yuzdesi",
        color="Sonme_Durumu",
        size=filtered_df["Alev_Yayilim_Hizi_mms"].fillna(1) + 3, # 0 değerlerinin görünmesi için +3 baz boyut
        hover_name="Yakit_Turu",
        hover_data=["Deney_Kaynagi", "Basinc_kPa", "Yangin_Risk_Skoru"],
        color_discrete_map={"Söndü": "#2ecc71", "Yanmaya Devam Etti": "#e74c3c", "Bilinmiyor": "#95a5a6"},
        labels={
            "Hava_Akis_Hizi_cms": "Kabin Hava Akış Hızı (cm/s)",
            "Oksijen_Yuzdesi": "Oksijen Konsantrasyonu (%)",
            "Sonme_Durumu": "Deney Sonucu"
        }
    )
    # ISS ve Artemis referans çizgileri ekle
    fig_scatter.add_hline(y=21.0, line_dash="dash", line_color="cyan", annotation_text="ISS O₂ (%21)")
    fig_scatter.add_hline(y=34.0, line_dash="dot", line_color="orange", annotation_text="Artemis O₂ (%34)")
    st.plotly_chart(fig_scatter, use_container_width=True)

with right_chart:
    st.subheader("2. Malzeme Bazlı Risk Sıralaması")
    st.caption("En yüksek yangın riski taşıyan malzemeler ve görev profilleri")
    
    fig_bar = px.bar(
        filtered_df.sort_values("Yangin_Risk_Skoru", ascending=True),
        x="Yangin_Risk_Skoru",
        y="Yakit_Turu",
        color="Yangin_Risk_Skoru",
        orientation="h",
        color_continuous_scale="YlOrRd",
        range_x=[0, 10],
        labels={"Yangin_Risk_Skoru": "Risk Skoru (1-10)", "Yakit_Turu": "Malzeme / Yakıt"}
    )
    st.plotly_chart(fig_bar, use_container_width=True)

# --- DETAYLI VERİ VE OTOMATİK GÜVENLİK NOTU ---
st.subheader("3. Deney Seçimi ve Güvenlik Özeti")
selected_sample = st.selectbox("İncelemek istediğiniz deney numunesini seçin:", filtered_df["Numune_ID"] + " - " + filtered_df["Yakit_Turu"])
row = filtered_df[(filtered_df["Numune_ID"] + " - " + filtered_df["Yakit_Turu"]) == selected_sample].iloc[0]

st.info(f"""
**🔎 SI-Powered Güvenlik Özeti ({row['Deney_Kaynagi']}):**
* **Ortam:** {row['Gorev_Profili']} altında, **{row['Hava_Akis_Hizi_cms']} cm/s** havalandırma akışında test edildi.
* **Davranış:** Malzeme **{row['Sonme_Durumu'].upper()}** ve maksimum **{row['Maks_Sicaklik_K']} K** sıcaklığa ulaştı.
* **Mühendislik Tavsiyesi:** {'⚠️ Bu malzeme düşük hava akışında bile sönmüyor. Kabin içi havalandırma kesilse dahi yangın devam edebilir; aktif söndürücü (CO2/su sisi) gerektirir.' if row['Sonme_Durumu'] == 'Yanmaya Devam Etti' else '✅ Mevcut kabin koşullarında alev kendi kendini sürdüremeyip sönmüştür. Güvenli eşik içerisindedir.'}
""")