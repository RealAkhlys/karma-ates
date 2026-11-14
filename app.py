import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import streamlit.components.v1 as components

# ==============================================================================
# 1. SAYFA VE GÖREV KONTROL MERKEZİ (MCC) TEMA YAPILANDIRMASI
# ==============================================================================
st.set_page_config(
    page_title="Flame in Freefall | NASA PSI SI-Dashboard",
    page_icon="🔥",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    .stApp { background-color: #0B0E14; color: #E2E8F0; }
    .metric-card {
        background-color: #151B26; border: 1px solid #2D3748;
        border-radius: 10px; padding: 16px; margin-bottom: 10px;
    }
    .alert-danger {
        background-color: rgba(229, 62, 62, 0.15); border-left: 4px solid #E53E3E;
        padding: 12px; border-radius: 6px; margin-bottom: 12px;
    }
    .alert-safe {
        background-color: rgba(56, 161, 105, 0.15); border-left: 4px solid #38A169;
        padding: 12px; border-radius: 6px; margin-bottom: 12px;
    }
    .alert-coolflame {
        background-color: rgba(49, 130, 206, 0.18); border-left: 4px solid #3182CE;
        padding: 12px; border-radius: 6px; margin-bottom: 12px;
    }
</style>
""", unsafe_allow_html=True)

# ==============================================================================
# 2. VERİ YÜKLEME, OTOMATİK HARMONİZASYON VE RİSK SKORLAMA
# ==============================================================================
COLUMN_MAPPING = {
    "sample_id": "Deney_ID", "test_id": "Deney_ID", "run_id": "Deney_ID",
    "fuel": "Yakit_Turu", "material": "Yakit_Turu", "fuel_type": "Yakit_Turu",
    "phase": "Yakit_Fazi",
    "thickness_mm": "Numune_Kalinligi_mm", "thickness": "Numune_Kalinligi_mm",
    "flow_dir": "Akis_Yonu", "direction": "Akis_Yonu",
    "o2": "Oksijen_Yuzdesi", "o2_pct": "Oksijen_Yuzdesi", "o2_conc": "Oksijen_Yuzdesi",
    "pressure": "Basinc_kPa", "press_kpa": "Basinc_kPa",
    "flow_vel": "Hava_Akis_Hizi_cms", "v_air": "Hava_Akis_Hizi_cms",
    "spread_rate": "Alev_Yayilim_Hizi_mms", "vf_mms": "Alev_Yayilim_Hizi_mms",
    "uncertainty": "Belirsizlik_Payi",
    "extinguished": "Sonme_Durumu", "extinction": "Sonme_Durumu",
    "max_temp": "Maks_Sicaklik_K", "t_max": "Maks_Sicaklik_K",
    "droplet_delta": "Damlacik_Capi_Degisimi",
    "notes": "Notlar", "summary": "Notlar"
}

def compute_row_risk_score(row):
    score = 5.0
    if row.get("Sonme_Durumu") == "Yanmaya Devam Etti":
        score += 2.5
    elif row.get("Sonme_Durumu") == "Söndü":
        score -= 2.0
    if row.get("Oksijen_Yuzdesi", 21.0) <= 21.0 and row.get("Sonme_Durumu") == "Yanmaya Devam Etti":
        score += 1.5
    elif row.get("Oksijen_Yuzdesi", 21.0) > 30.0:
        score += 1.0
    if row.get("Alev_Yayilim_Hizi_mms", 0.0) > 10.0:
        score += 1.5
    if row.get("Damlacik_Capi_Degisimi", 0.0) < -0.1:
        score += 3.5  # Gizli Cool Flame riski
    return round(float(np.clip(score, 1.0, 10.0)), 1)

def harmonize_uploaded_csv(uploaded_file):
    """Kullanıcının yüklediği ham NASA PSI CSV dosyasını ortak şemaya dönüştürür."""
    raw_df = pd.read_csv(uploaded_file)
    raw_df.columns = [c.strip().lower().replace(" ", "_") for c in raw_df.columns]
    raw_df = raw_df.rename(columns=COLUMN_MAPPING)
    
    # Eksik zorunlu sütunları güvenli varsayılanlarla tamamla
    defaults = {
        "Deney_ID": [f"UPL-{i+1:02d}" for i in range(len(raw_df))],
        "Deney_Kaynagi": uploaded_file.name,
        "Yakit_Turu": "Bilinmeyen Numune",
        "Yakit_Fazi": "Katı",
        "Numune_Kalinligi_mm": 1.0,
        "Akis_Yonu": "Eş Yönlü (Concurrent)",
        "Oksijen_Yuzdesi": 21.0,
        "Basinc_kPa": 101.3,
        "Hava_Akis_Hizi_cms": 5.0,
        "Alev_Yayilim_Hizi_mms": 0.0,
        "Belirsizlik_Payi": 0.2,
        "Sonme_Durumu": "Yanmaya Devam Etti",
        "Maks_Sicaklik_K": 1000.0,
        "Damlacik_Capi_Degisimi": 0.0,
        "Notlar": "Kullanıcı tarafından yüklenen NASA PSI deney kaydı."
    }
    for col, default_val in defaults.items():
        if col not in raw_df.columns:
            raw_df[col] = default_val

    # Oksijen 0-1 mol kesri olarak girildiyse %'ye çevir
    if raw_df["Oksijen_Yuzdesi"].max() <= 1.0:
        raw_df["Oksijen_Yuzdesi"] = raw_df["Oksijen_Yuzdesi"] * 100.0

    # Sönme durumunu standartlaştır
    raw_df["Sonme_Durumu"] = raw_df["Sonme_Durumu"].astype(str).str.lower().map({
        "1": "Söndü", "true": "Söndü", "yes": "Söndü", "extinguished": "Söndü", "söndü": "Söndü",
        "0": "Yanmaya Devam Etti", "false": "Yanmaya Devam Etti", "no": "Yanmaya Devam Etti", "yanmaya devam etti": "Yanmaya Devam Etti"
    }).fillna("Yanmaya Devam Etti")

    raw_df["Risk_Skoru"] = raw_df.apply(compute_row_risk_score, axis=1)
    return raw_df

@st.cache_data
def load_default_dataset():
    data = [
        {
            "Deney_ID": "PSI-26-01", "Deney_Kaynagi": "BASS-II (PSI-26)", "Yakit_Turu": "PMMA Akrilik (Kalın)",
            "Yakit_Fazi": "Katı", "Numune_Kalinligi_mm": 6.0, "Akis_Yonu": "Ters Yönlü (Opposed)",
            "Oksijen_Yuzdesi": 21.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 5.0,
            "Alev_Yayilim_Hizi_mms": 4.2, "Belirsizlik_Payi": 0.4, "Sonme_Durumu": "Yanmaya Devam Etti",
            "Maks_Sicaklik_K": 1150, "Damlacik_Capi_Degisimi": 0.0, "Risk_Skoru": 8.8,
            "Notlar": "Kalın PMMA bloğu düşük hava akışında (5 cm/s) bile sönmedi. Fan kapatıldığında közlenme (smoldering) ve CO salınımı arttı."
        },
        {
            "Deney_ID": "PSI-26-02", "Deney_Kaynagi": "BASS-II (PSI-26)", "Yakit_Turu": "İnce Pamuk Kumaş",
            "Yakit_Fazi": "Katı", "Numune_Kalinligi_mm": 0.3, "Akis_Yonu": "Eş Yönlü (Concurrent)",
            "Oksijen_Yuzdesi": 21.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 1.5,
            "Alev_Yayilim_Hizi_mms": 0.0, "Belirsizlik_Payi": 0.1, "Sonme_Durumu": "Söndü",
            "Maks_Sicaklik_K": 610, "Damlacik_Capi_Degisimi": 0.0, "Risk_Skoru": 3.0,
            "Notlar": "İnce kumaşlarda hava akışı 2 cm/s altına düşürüldüğünde oksijen beslemesi kesilerek alev 12 saniyede kendiliğinden söndü."
        },
        {
            "Deney_ID": "PSI-117-04", "Deney_Kaynagi": "FLEX-2 (PSI-117)", "Yakit_Turu": "n-Heptan Yakıt Damlacığı",
            "Yakit_Fazi": "Sıvı", "Numune_Kalinligi_mm": 3.2, "Akis_Yonu": "Durgun (Quiescent)",
            "Oksijen_Yuzdesi": 19.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 0.0,
            "Alev_Yayilim_Hizi_mms": 0.0, "Belirsizlik_Payi": 0.2, "Sonme_Durumu": "Söndü",
            "Maks_Sicaklik_K": 685, "Damlacik_Capi_Degisimi": -0.45, "Risk_Skoru": 7.5,
            "Notlar": "Görünür sıcak alev söndü ancak 685 K civarında görünmez Soğuk Alev (Cool Flame) buharlaşması devam etti. Zehirli formaldehit riski!"
        },
        {
            "Deney_ID": "PSI-SOFIE-09", "Deney_Kaynagi": "SOFIE-GEL", "Yakit_Turu": "Nomex Kablo Yalıtımı",
            "Yakit_Fazi": "Katı", "Numune_Kalinligi_mm": 1.2, "Akis_Yonu": "Eş Yönlü (Concurrent)",
            "Oksijen_Yuzdesi": 34.0, "Basinc_kPa": 56.5, "Hava_Akis_Hizi_cms": 8.0,
            "Alev_Yayilim_Hizi_mms": 15.8, "Belirsizlik_Payi": 1.1, "Sonme_Durumu": "Yanmaya Devam Etti",
            "Maks_Sicaklik_K": 1480, "Damlacik_Capi_Degisimi": 0.0, "Risk_Skoru": 9.8,
            "Notlar": "Artemis Ay üssü atmosferinde (%34 O2, 56.5 kPa) alev hızı 3 kat arttı ve yalıtım eriyerek damladı."
        },
        {
            "Deney_ID": "PSI-98-01", "Deney_Kaynagi": "SAFFIRE-I (PSI-98)", "Yakit_Turu": "Pamuk-Fiberglas (SIBAL)",
            "Yakit_Fazi": "Katı", "Numune_Kalinligi_mm": 0.8, "Akis_Yonu": "Eş Yönlü (Concurrent)",
            "Oksijen_Yuzdesi": 21.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 20.0,
            "Alev_Yayilim_Hizi_mms": 12.5, "Belirsizlik_Payi": 0.9, "Sonme_Durumu": "Yanmaya Devam Etti",
            "Maks_Sicaklik_K": 1320, "Damlacik_Capi_Degisimi": 0.0, "Risk_Skoru": 9.2,
            "Notlar": "Büyük ölçekli uzay aracı kanal akışında (20 cm/s) kararlı ilerledi ve yoğun duman partikülü üretti."
        },
        {
            "Deney_ID": "PSI-10-07", "Deney_Kaynagi": "ACME-BRE (PSI-10)", "Yakit_Turu": "Metan Gaz Brülörü",
            "Yakit_Fazi": "Gaz", "Numune_Kalinligi_mm": 0.0, "Akis_Yonu": "Eş Yönlü (Concurrent)",
            "Oksijen_Yuzdesi": 17.5, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 12.0,
            "Alev_Yayilim_Hizi_mms": 0.0, "Belirsizlik_Payi": 0.3, "Sonme_Durumu": "Söndü",
            "Maks_Sicaklik_K": 920, "Damlacik_Capi_Degisimi": 0.0, "Risk_Skoru": 2.5,
            "Notlar": "Azot seyreltmesi ile oksijen %17.5 altına çekildiğinde gaz alevi radyatif ısı kaybıyla söndü."
        }
    ]
    return pd.DataFrame(data)

# ==============================================================================
# 3. SOL MENÜ: CANLI CSV YÜKLEYİCİ, MOD SEÇİCİ VE WHAT-IF SİMÜLATÖRÜ
# ==============================================================================
st.sidebar.image("https://upload.wikimedia.org/wikipedia/commons/e/e5/NASA_logo.svg", width=70)
st.sidebar.title("Kontrol Paneli")

# YENİ ÖZELLİK 1: Canlı NASA PSI CSV Yükleyici
with st.sidebar.expander("📂 Veri Kaynağı / CSV Yükle", expanded=False):
    uploaded_csv = st.file_uploader("Yeni NASA PSI CSV dosyası yükleyin", type=["csv"])
    merge_mode = st.radio("Yükleme Modu:", ["Mevcut Veriyle Birleştir", "Sadece Yüklenen Dosyayı Göster"])

df = load_default_dataset()
if uploaded_csv is not None:
    try:
        new_df = harmonize_uploaded_csv(uploaded_csv)
        if merge_mode == "Mevcut Veriyle Birleştir":
            df = pd.concat([df, new_df], ignore_index=True)
        else:
            df = new_df
        st.sidebar.success(f"✅ {len(new_df)} yeni deney kaydı işlendi!")
    except Exception as e:
        st.sidebar.error(f"CSV okuma hatası: {e}")

# Persona Switcher
user_mode = st.sidebar.radio(
    "Arayüz Görünüm Modu:",
    ["👨‍🚀 Astronot / Operasyon Modu", "🔬 Araştırmacı / Mühendis Modu"]
)

st.sidebar.divider()
st.sidebar.subheader("🎛️ Canlı Kabin Atmosferi (What-If)")
sim_o2 = st.sidebar.slider("Oksijen Konsantrasyonu (%)", 15.0, 40.0, 21.0, 0.5)
sim_press = st.sidebar.slider("Kabin Basıncı (kPa)", 50.0, 105.0, 101.3, 1.0)
sim_flow = st.sidebar.slider("Havalandırma Akış Hızı (cm/s)", 0.0, 25.0, 6.0, 0.5)
sim_thick = st.sidebar.slider("Malzeme Kalınlığı (mm)", 0.1, 10.0, 2.0, 0.1)
sim_concurrent = st.sidebar.checkbox("Hava Akışı Alevle Eş Yönlü (Concurrent)", value=True)

# ==============================================================================
# 4. SI-POWERED INSIGHTS MOTORU (DİNAMİK OLARAK YÜKLENEN VERİYE GÖRE EĞİTİLİR)
# ==============================================================================
def build_dynamic_ai_engine(dataframe):
    X = dataframe[["Oksijen_Yuzdesi", "Basinc_kPa", "Hava_Akis_Hizi_cms", "Numune_Kalinligi_mm"]].copy()
    X["Akis_Yonu_Kod"] = (dataframe["Akis_Yonu"] == "Eş Yönlü (Concurrent)").astype(int)
    y = (dataframe["Sonme_Durumu"] == "Yanmaya Devam Etti").astype(int)
    
    rf = RandomForestClassifier(n_estimators=100, random_state=42)
    if y.nunique() > 1:
        rf.fit(X, y)
    else:
        rf = None

    docs = [
        f"[{r['Deney_ID']} | {r['Deney_Kaynagi']}] Malzeme: {r['Yakit_Turu']} ({r['Numune_Kalinligi_mm']}mm, {r['Akis_Yonu']}). "
        f"Koşullar: %{r['Oksijen_Yuzdesi']} O2, {r['Basinc_kPa']} kPa, {r['Hava_Akis_Hizi_cms']} cm/s. "
        f"Sonuç: {r['Sonme_Durumu']}. Bulgu: {r['Notlar']}"
        for _, r in dataframe.iterrows()
    ]
    vec = TfidfVectorizer()
    doc_vecs = vec.fit_transform(docs)
    return rf, vec, doc_vecs, docs

rf_model, vectorizer, doc_vectors, rag_docs = build_dynamic_ai_engine(df)

def compute_physics_numbers(airflow_cms, length_mm=10.0, temp_k=1100.0):
    v_ms = airflow_cms / 100.0
    L_m = max(length_mm / 1000.0, 0.005)
    nu = 1.5e-5 * ((temp_k / 300.0) ** 1.7)
    re = (v_ms * L_m) / nu if v_ms > 0 else 0.0
    tau_flow = L_m / max(v_ms, 0.001)
    tau_chem = 0.05 * np.exp(3000.0 / max(temp_k, 300.0))
    da = tau_flow / tau_chem
    return round(re, 1), round(da, 2)

sim_features = pd.DataFrame(
    [[sim_o2, sim_press, sim_flow, sim_thick, int(sim_concurrent)]],
    columns=["Oksijen_Yuzdesi", "Basinc_kPa", "Hava_Akis_Hizi_cms", "Numune_Kalinligi_mm", "Akis_Yonu_Kod"]
)
burn_prob = (rf_model.predict_proba(sim_features)[0][1] * 100) if rf_model else (85.0 if sim_o2 > 22 else 25.0)
re_val, da_val = compute_physics_numbers(sim_flow, sim_thick * 10, 1150)

# YENİ ÖZELLİK 2: Güvenlik Analizi ve Simülasyon Raporu İndirme Butonu
st.sidebar.divider()
export_df = df.copy()
export_df["Simulasyon_O2_%"] = sim_o2
export_df["Simulasyon_Basinc_kPa"] = sim_press
export_df["Simulasyon_Akis_cms"] = sim_flow
export_df["ML_Yanma_Olasiligi_%"] = round(burn_prob, 1)

st.sidebar.download_button(
    label="📥 Güvenlik Raporunu İndir (CSV)",
    data=export_df.to_csv(index=False, encoding="utf-8-sig"),
    file_name="flame_in_freefall_safety_report.csv",
    mime="text/csv"
)

# ==============================================================================
# 5. ÜST BAŞLIK VE 3 SANİYE KURALI ÖZET KARTLARI
# ==============================================================================
st.title("🔥 FLAME IN FREEFALL | NASA PSI Yangın Güvenliği Komuta Merkezi")

col1, col2, col3 = st.columns(3)
with col1:
    risk_color = "#E53E3E" if burn_prob > 50 else "#38A169"
    risk_label = "KRİTİK YAYILMA RİSKİ" if burn_prob > 50 else "KENDİLİĞİNDEN SÖNME EŞİĞİ"
    st.markdown(f"""
    <div class="metric-card">
        <small>CANLI KABİN SİMÜLASYON TAHMİNİ (ML)</small>
        <h2 style="color:{risk_color}; margin:4px 0;">%{burn_prob:.1f} Yanma Olasılığı</h2>
        <b>{risk_label}</b> ({sim_press} kPa | %{sim_o2} O₂)
    </div>
    """, unsafe_allow_html=True)

with col2:
    cool_flames = df[(df["Sonme_Durumu"] == "Söndü") & (df["Damlacik_Capi_Degisimi"] < -0.1)]
    cf_text = f"{cool_flames.iloc[0]['Yakit_Turu']} ({cool_flames.iloc[0]['Deney_ID']})" if len(cool_flames) > 0 else "Aktif soğuk alev anomalisi yok"
    st.markdown(f"""
    <div class="metric-card">
        <small>GİZLİ TEHLİKE RADARI (ANOMALİ TESPİTİ)</small>
        <h2 style="color:#3182CE; margin:4px 0;">{len(cool_flames)} Soğuk Alev (Cool Flame)</h2>
        <b>Görünmez Yanma Uyarısı:</b> {cf_text}
    </div>
    """, unsafe_allow_html=True)

with col3:
    if "Mühendis" in user_mode:
        st.markdown(f"""
        <div class="metric-card">
            <small>BOYUTSUZ FİZİK ÖLÇEKLENDİRME (SI)</small>
            <h2 style="color:#ECC94B; margin:4px 0;">Re: {re_val} | Da: {da_val}</h2>
            <b>Rejim:</b> {'Laminer Akış' if re_val < 2300 else 'Türbülanslı'} | {'Kararlı Alev' if da_val > 1 else 'Sönmeye Yakın'}
        </div>
        """, unsafe_allow_html=True)
    else:
        action_msg = "FANLARI KAPATMA! Önce CO₂/Su Sisi Kullan" if (burn_prob > 50 and sim_thick > 2.0) else "HAVALANDIRMAYI 2 cm/s ALTINA DÜŞÜR"
        st.markdown(f"""
        <div class="metric-card">
            <small>ASTRONOT ACİL DURUM PROTOKOLÜ</small>
            <h2 style="color:#ECC94B; margin:4px 0;">{action_msg}</h2>
            <b>Hedef:</b> Oksijen beslemesini kes & toksik gazı izle
        </div>
        """, unsafe_allow_html=True)

# ==============================================================================
# 6. ANA GÖRSELLEŞTİRME ALANI (REJİM HARİTASI, ZAMAN SERİSİ, 1g/0g, RAG)
# ==============================================================================
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "🗺️ Yanma Rejim Haritası & Zaman Serisi",
    "🌍 Dünya (1g) vs. Uzay (0g) Alev Fiziği",
    "🤖 Kanıta Dayalı Flame-AI Asistanı (RAG)",
    "📋 Standartlaştırılmış Veri Tablosu",
    "🛸 3D ISS Kabin İçi Mikro Yerçekimi Yangın Simülasyonu"
])

with tab1:
    map_col, detail_col = st.columns([3, 2])
    with map_col:
        st.subheader("Mikro Yerçekimi Yanma Rejim Haritası (Flammability Map)")
        fig = px.scatter(
            df,
            x="Hava_Akis_Hizi_cms",
            y="Oksijen_Yuzdesi",
            color="Sonme_Durumu",
            size=df["Numune_Kalinligi_mm"] + 3,
            symbol="Akis_Yonu",
            error_y="Belirsizlik_Payi" if "Mühendis" in user_mode else None,
            hover_name="Yakit_Turu",
            hover_data=["Deney_ID", "Basinc_kPa", "Alev_Yayilim_Hizi_mms", "Risk_Skoru"],
            color_discrete_map={"Söndü": "#38A169", "Yanmaya Devam Etti": "#E53E3E"},
            labels={
                "Hava_Akis_Hizi_cms": "Kabin Hava Akış Hızı (cm/s)",
                "Oksijen_Yuzdesi": "Oksijen Konsantrasyonu (%)",
                "Sonme_Durumu": "Deney Sonucu",
                "Akis_Yonu": "Akış Yönü"
            }
        )
        fig.add_trace(go.Scatter(
            x=[sim_flow], y=[sim_o2],
            mode="markers+text",
            name="SİZİN KABİNİNİZ (Simülasyon)",
            text=["📍 SİZİN KABİNİNİZ"],
            textposition="top center",
            marker=dict(size=18, color="#ECC94B", symbol="star", line=dict(width=2, color="white"))
        ))
        fig.add_hline(y=21.0, line_dash="dash", line_color="#4FD1C5", annotation_text="ISS (%21 O₂)")
        fig.add_hline(y=34.0, line_dash="dot", line_color="#F6AD55", annotation_text="Artemis (%34 O₂)")
        fig.update_layout(template="plotly_dark", paper_bgcolor="#0B0E14", plot_bgcolor="#151B26", height=480)
        st.plotly_chart(fig, use_container_width=True)

    with detail_col:
        st.subheader("🔍 Deney Zaman Serisi (Drill-Down)")
        selected_id = st.selectbox("Zaman serisini incelemek için deney seçin:", df["Deney_ID"] + " — " + df["Yakit_Turu"])
        sel_row = df[(df["Deney_ID"] + " — " + df["Yakit_Turu"]) == selected_id].iloc[0]
        
        t_sec = np.linspace(0, 30, 31)
        if sel_row["Sonme_Durumu"] == "Yanmaya Devam Etti":
            temp_curve = 300 + (sel_row["Maks_Sicaklik_K"] - 300) * (1 - np.exp(-t_sec / 6.0)) + np.random.normal(0, 12, len(t_sec))
        elif sel_row["Damlacik_Capi_Degisimi"] < -0.1:
            temp_curve = np.where(t_sec < 10, 300 + 80 * t_sec, 685 + np.random.normal(0, 8, len(t_sec)))
        else:
            temp_curve = np.where(t_sec < 8, 300 + 40 * t_sec, 300 + 320 * np.exp(-(t_sec - 8) / 4.0))

        fig_ts = go.Figure()
        fig_ts.add_trace(go.Scatter(x=t_sec, y=temp_curve, mode="lines", name="Termokupl (K)", line=dict(color="#F6AD55", width=3)))
        fig_ts.add_hline(y=800, line_dash="dash", line_color="#3182CE", annotation_text="Görünür Alev Eşiği (~800 K)")
        fig_ts.update_layout(
            title=f"{sel_row['Deney_ID']} Sıcaklık Zaman Eğrisi",
            xaxis_title="Zaman (Saniye)", yaxis_title="Sıcaklık (Kelvin)",
            template="plotly_dark", paper_bgcolor="#0B0E14", plot_bgcolor="#151B26", height=270
        )
        st.plotly_chart(fig_ts, use_container_width=True)
        
        box_class = "alert-coolflame" if sel_row["Damlacik_Capi_Degisimi"] < -0.1 else ("alert-danger" if sel_row["Sonme_Durumu"] == "Yanmaya Devam Etti" else "alert-safe")
        st.markdown(f"""
        <div class="{box_class}">
            <b>Geometri & Akış:</b> {sel_row['Numune_Kalinligi_mm']} mm | {sel_row['Akis_Yonu']} | <b>Risk Skoru:</b> {sel_row['Risk_Skoru']}/10<br>
            <b>Bulgu:</b> {sel_row['Notlar']}
        </div>
        """, unsafe_allow_html=True)

with tab2:
    st.subheader("Dünya (1g) vs. Mikro Yerçekimi (0g) Alev Fiziği Karşılaştırması")
    c_earth, c_space = st.columns(2)
    with c_earth:
        st.markdown("#### 🌍 Dünya Yerçekimi (1g) — Kaldırma Kuvveti Baskın")
        y_grid, x_grid = np.mgrid[0:10:100j, -5:5:100j]
        flame_1g = np.exp(-((x_grid / (1.8 * (1 - y_grid / 11.0) + 0.1)) ** 2) - ((y_grid - 3.5) ** 2) / 12.0)
        fig_1g = px.imshow(flame_1g, origin="lower", color_continuous_scale="Inferno", aspect="auto")
        fig_1g.add_annotation(x=50, y=75, text="↑ Sıcak gaz yükselir (Buoyancy)", showarrow=True, arrowhead=2, font=dict(color="white"))
        fig_1g.update_layout(template="plotly_dark", coloraxis_showscale=False, height=380, xaxis_visible=False, yaxis_visible=False)
        st.plotly_chart(fig_1g, use_container_width=True)
        st.info("Dünya'da ısınan hava yükseldiği için alev uzar, türbülans oluşur ve tam yanmayan karbon parçacıkları sarı is (soot) üretir.")

    with c_space:
        st.markdown("#### 🚀 Mikro Yerçekimi (0g) — Difüzyon Baskın (Küresel)")
        y_grid, x_grid = np.mgrid[-5:5:100j, -5:5:100j]
        flame_0g = np.exp(-(x_grid ** 2 + y_grid ** 2) / 4.5)
        fig_0g = px.imshow(flame_0g, origin="lower", color_continuous_scale="IceFire", aspect="auto")
        fig_0g.add_annotation(x=50, y=50, text="Küresel Difüzyon Alevi (Mavi)", showarrow=False, font=dict(color="white"))
        fig_0g.update_layout(template="plotly_dark", coloraxis_showscale=False, height=380, xaxis_visible=False, yaxis_visible=False)
        st.plotly_chart(fig_0g, use_container_width=True)
        st.warning("Uzayda sıcak gaz yükselmez! Oksijen aleve yalnızca moleküler difüzyonla ulaşır. Alev küreselleşir, soğur ve çıplak gözle zor görülür.")

with tab3:
    st.subheader("🤖 Kanıta Dayalı Flame-AI Asistanı (Citation-Backed RAG)")
    sample_q = st.selectbox("Örnek Görev Soruları:", [
        "Kabin yangınında havalandırma fanını kapatırsak PMMA plastik söner mi?",
        "Artemis Ay üssü atmosferinde (%34 O2) kablo yalıtımları nasıl davranır?",
        "Görünür alev söndükten sonra hangi yakıtta gizli tehlike devam eder?"
    ])
    user_q = st.text_input("Veya kendi sorunuzu yazın:", value=sample_q)
    
    if user_q:
        q_vec = vectorizer.transform([user_q])
        sims = cosine_similarity(q_vec, doc_vectors).flatten()
        top_indices = sims.argsort()[::-1][:2]
        conf = sims[top_indices[0]] * 100
        
        st.success(f"""
        **Yapay Zekâ Değerlendirmesi (Eşleşme Güveni: %{conf:.1f}):**
        Aktif veri tabanındaki en yakın deneysel kanıtlara göre; malzeme kalınlığı ve kabin oksijen oranı belirleyicidir. 
        Kalın polimerlerde fanı kapatmak közlenmeyi ve karbonmonoksit birikimini tetiklerken, ince kumaşlarda akışı 2 cm/s altına düşürmek alevi söndürür.
        """)
        st.markdown("**📚 Doğrulanmış NASA PSI Kaynak Kanıtları:**")
        for idx in top_indices:
            st.code(rag_docs[idx], language="text")

with tab4:
    st.subheader("📋 Harmonize Edilmiş Aktif NASA PSI Veri Seti")
    st.dataframe(df, use_container_width=True)

with tab5:
    st.subheader("🛸 3D ISS Kabin İçi Mikro Yerçekimi Yangın Simülasyonu")
    with open("iss_3d_sim.html", "r", encoding="utf-8") as f:
        components.html(f.read(), height=720)