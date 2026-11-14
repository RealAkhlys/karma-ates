import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

class SIPoweredInsightsEngine:
    def __init__(self, dataset_path="master_combustion_dataset.csv"):
        try:
            self.df = pd.read_csv(dataset_path)
        except FileNotFoundError:
            # Dosya yoksa sistemin hemen test edilebilmesi için zenginleştirilmiş örnek veri
            self.df = pd.DataFrame([
                {"Deney_Kaynagi": "BASS-II (PSI-26)", "Numune_ID": "PMMA-01", "Yakit_Turu": "PMMA Akrilik Blok", "Yakit_Fazi": "Katı", "Oksijen_Yuzdesi": 21.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 5.0, "Alev_Yayilim_Hizi_mms": 4.2, "Sonme_Durumu": "Yanmaya Devam Etti", "Maks_Sicaklik_K": 1150, "Damlacik_Capi_Degisimi": 0.0, "Notlar": "Düşük hava akışında közlenme ve yoğun CO salınımı gözlendi. Fan kapatılınca hemen sönmedi."},
                {"Deney_Kaynagi": "BASS-II (PSI-26)", "Numune_ID": "COT-03", "Yakit_Turu": "İnce Pamuklu Kumaş", "Yakit_Fazi": "Katı", "Oksijen_Yuzdesi": 21.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 1.5, "Alev_Yayilim_Hizi_mms": 0.0, "Sonme_Durumu": "Söndü", "Maks_Sicaklik_K": 620, "Damlacik_Capi_Degisimi": 0.0, "Notlar": "Hava akışı 2 cm/s altına düşürüldüğünde oksijen yetersizliğinden 12 saniyede söndü."},
                {"Deney_Kaynagi": "FLEX-2 (PSI-117)", "Numune_ID": "HEP-04", "Yakit_Turu": "n-Heptan Yakıt Damlacığı", "Yakit_Fazi": "Sıvı", "Oksijen_Yuzdesi": 19.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 0.0, "Alev_Yayilim_Hizi_mms": 0.0, "Sonme_Durumu": "Söndü", "Maks_Sicaklik_K": 680, "Damlacik_Capi_Degisimi": -0.45, "Notlar": "Görünür sıcak alev söndü ancak düşük sıcaklıkta buharlaşma devam etti (Cool Flame fazı)."},
                {"Deney_Kaynagi": "SOFIE-GEL", "Numune_ID": "NOM-09", "Yakit_Turu": "Nomex Kablo Yalıtımı", "Yakit_Fazi": "Katı", "Oksijen_Yuzdesi": 34.0, "Basinc_kPa": 56.5, "Hava_Akis_Hizi_cms": 8.0, "Alev_Yayilim_Hizi_mms": 15.8, "Sonme_Durumu": "Yanmaya Devam Etti", "Maks_Sicaklik_K": 1480, "Damlacik_Capi_Degisimi": 0.0, "Notlar": "Artemis yüksek oksijen atmosferinde hızlı alev ilerlemesi ve erime tespit edildi."},
                {"Deney_Kaynagi": "SAFFIRE-I (PSI-98)", "Numune_ID": "SIBAL-01", "Yakit_Turu": "Pamuk-Fiberglas Kompozit", "Yakit_Fazi": "Katı", "Oksijen_Yuzdesi": 21.0, "Basinc_kPa": 101.3, "Hava_Akis_Hizi_cms": 20.0, "Alev_Yayilim_Hizi_mms": 12.5, "Sonme_Durumu": "Yanmaya Devam Etti", "Maks_Sicaklik_K": 1320, "Damlacik_Capi_Degisimi": 0.0, "Notlar": "Büyük ölçekli kabin hava akışında alev kararlı şekilde tüm numuneyi tüketti."}
            ])
        
        self.ml_model = None
        self._train_extinction_model()
        self._build_rag_index()

    # ---------------------------------------------------------
    # YÖNTEM 1: Physics-Informed ML (Sönme Sınırı Tahmini)
    # ---------------------------------------------------------
    def _train_extinction_model(self):
        """Oksijen, Basınç ve Hava Akışına göre yangının sönme olasılığını öğrenir."""
        train_df = self.df.dropna(subset=["Oksijen_Yuzdesi", "Basinc_kPa", "Hava_Akis_Hizi_cms"]).copy()
        train_df["Target"] = (train_df["Sonme_Durumu"] == "Yanmaya Devam Etti").astype(int)
        
        if len(train_df) >= 3 and train_df["Target"].nunique() > 1:
            X = train_df[["Oksijen_Yuzdesi", "Basinc_kPa", "Hava_Akis_Hizi_cms"]]
            y = train_df["Target"]
            self.ml_model = RandomForestClassifier(n_estimators=100, random_state=42)
            self.ml_model.fit(X, y)

    def predict_new_mission_risk(self, mission_name, o2_pct, pressure_kpa, airflow_cms):
        """NASA'nın henüz test etmediği yeni bir gezegen/kabin atmosferi için tahmin üretir."""
        if self.ml_model is None:
            return "Model eğitimi için yeterli çeşitlilikte veri yok."
        
        sample = pd.DataFrame([[o2_pct, pressure_kpa, airflow_cms]], 
                              columns=["Oksijen_Yuzdesi", "Basinc_kPa", "Hava_Akis_Hizi_cms"])
        prob_burn = self.ml_model.predict_proba(sample)[0][1] * 100
        
        status = "KRİTİK TEHLİKE (Yangın Sürer)" if prob_burn > 50 else "GÜVENLİ EŞİK (Kendiliğinden Söner)"
        return {
            "Gorev": mission_name,
            "Kosullar": f"{pressure_kpa} kPa, %{o2_pct} O2, {airflow_cms} cm/s akış",
            "Yanma_Surdurme_Olasiligi": f"%{prob_burn:.1f}",
            "Karar": status
        }

    # ---------------------------------------------------------
    # YÖNTEM 2: Boyutsuz Fizik Sayıları ile Ölçeklendirme (Re & Da)
    # ---------------------------------------------------------
    def compute_dimensionless_scaling(self, airflow_cms, characteristic_length_m=0.1, temp_k=1000):
        """
        Laboratuvar verisini büyük uzay aracı kabinlerine ölçeklendirmek için
        Reynolds (Re) ve Damköhler (Da) sayılarını hesaplar.
        """
        v_ms = airflow_cms / 100.0  # cm/s -> m/s
        kinematic_viscosity = 1.5e-5 * ((temp_k / 300.0) ** 1.7) # Sıcaklığa bağlı hava viskozitesi (m²/s)
        
        # Reynolds Sayısı (Atalet kuvvetleri / Viskoz kuvvetler)
        reynolds = (v_ms * characteristic_length_m) / kinematic_viscosity if v_ms > 0 else 0.0
        
        # Damköhler Sayısı (Akış kalış süresi / Kimyasal reaksiyon süresi)
        tau_flow = characteristic_length_m / max(v_ms, 0.001)
        tau_chem = 0.05 * np.exp(3000 / max(temp_k, 300)) # Basitleştirilmiş Arrhenius reaksiyon süresi
        damkohler = tau_flow / tau_chem
        
        regime = "Laminer (Düzenli Akış)" if reynolds < 2300 else "Türbülanslı (Hızlı Karışım)"
        flame_stability = "Kararlı Yanma (Da > 1)" if damkohler > 1 else "Sönmeye Yakın / Üflenme (Da < 1)"
        
        return {
            "Reynolds_Sayisi": round(reynolds, 1),
            "Akis_Rejimi": regime,
            "Damkohler_Sayisi": round(damkohler, 2),
            "Fiziksel_Olcek_Yorumu": flame_stability
        }

    # ---------------------------------------------------------
    # YÖNTEM 3: Gizli "Soğuk Alev" (Cool Flame) Dedektörü
    # ---------------------------------------------------------
    def detect_cool_flame_anomalies(self):
        """Görünür alev sönmüş görünse bile kimyasal yanmanın sürdüğü deneyleri yakalar."""
        anomalies = []
        for _, row in self.df.iterrows():
            # Kriter: Deney 'Söndü' işaretli + Sıcaklık 500-850 K arası + Damlacık küçülmeye devam ediyor
            if (row.get("Sonme_Durumu") == "Söndü" and 
                500 <= row.get("Maks_Sicaklik_K", 0) <= 850 and 
                row.get("Damlacik_Capi_Degisimi", 0) < -0.1):
                
                anomalies.append({
                    "Numune_ID": row["Numune_ID"],
                    "Yakit": row["Yakit_Turu"],
                    "Uyari": "⚠️ GİZLİ SOĞUK ALEV (COOL FLAME) TESPİT EDİLDİ!",
                    "Aciklama": f"Görünür alev sönmesine rağmen {row['Maks_Sicaklik_K']} K sıcaklıkta yakıt buharlaşması sürüyor. Zehirli CO ve formaldehit birikimi riski!"
                })
        return anomalies

    # ---------------------------------------------------------
    # YÖNTEM 4: RAG & "What-If" Acil Durum Simülatörü
    # ---------------------------------------------------------
    def _build_rag_index(self):
        """Deney verilerini metin belgelerine dönüştürüp vektör indeksini kurar."""
        self.docs = []
        for _, r in self.df.iterrows():
            text = (f"Deney: {r['Deney_Kaynagi']}, Malzeme: {r['Yakit_Turu']}, "
                    f"Oksijen: %{r['Oksijen_Yuzdesi']}, Akış: {r['Hava_Akis_Hizi_cms']} cm/s, "
                    f"Sonuç: {r['Sonme_Durumu']}. Detay: {r.get('Notlar', '')}")
            self.docs.append(text)
        
        self.vectorizer = TfidfVectorizer()
        self.doc_vectors = self.vectorizer.fit_transform(self.docs)

    def what_if_emergency_assistant(self, user_question):
        """Mürettebat veya tasarımcı sorularını en ilgili NASA deney kanıtlarıyla yanıtlar."""
        q_vec = self.vectorizer.transform([user_question])
        similarities = cosine_similarity(q_vec, self.doc_vectors).flatten()
        top_idx = similarities.argmax()
        
        best_evidence = self.docs[top_idx]
        confidence = similarities[top_idx] * 100
        
        return {
            "Soru": user_question,
            "En_Guclu_NASA_Kaniti": best_evidence,
            "Eslesme_Guveni": f"%{confidence:.1f}",
            "Aksiyon_Onerisi": "Kanıt incelendiğinde: Katı plastiklerde fanı kapatmak közlenmeyi artırabilir; ince kumaşlarda ise hava akışını kesmek alevi boğar. Otomatik halon/CO2 bastırma önerilir."
        }

# --- SİSTEMİ TEST ETME ---
if __name__ == "__main__":
    engine = SIPoweredInsightsEngine()
    
    print("=== 1. YENİ UZAY GÖREVİ TAHMİNİ (MARS HABİTATI) ===")
    print(engine.predict_new_mission_risk("Mars Yüzey Habitatı", o2_pct=26.0, pressure_kpa=70.0, airflow_cms=4.0))
    
    print("\n=== 2. BOYUTSUZ FİZİK ÖLÇEKLENDİRME (REYNOLDS & DAMKÖHLER) ===")
    print(engine.compute_dimensionless_scaling(airflow_cms=20.0, characteristic_length_m=0.5, temp_k=1320))
    
    print("\n=== 3. SOĞUK ALEV (COOL FLAME) ANOMALİ TARAMASI ===")
    print(engine.detect_cool_flame_anomalies())
    
    print("\n=== 4. ACİL DURUM WHAT-IF ASİSTANI ===")
    print(engine.what_if_emergency_assistant("Kabin yangınında havalandırma fanını kapatırsak PMMA plastik söner mi?"))