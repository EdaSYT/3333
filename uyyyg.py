import streamlit as st
import pandas as pd
from ortools.sat.python import cp_model

# Sayfa Yapılandırması
st.set_page_config(layout="wide", page_title="Hattı Dengeleme Optimizasyonu")
st.title("🏭 Komple Montaj Hattı Dengeleme Sistemi")

# =========================================================
# VERİ SETİ (İşlem Süreleri ve Öncelikler)
# =========================================================
t_raw = {
    1: 2.43,  2: 9.79,  3: 2.12,  4: 9.92,  5: 4.66,  6: 11.58, 7: 1.01,  8: 1.44,  9: 9.66, 10: 10.30,
    11: 0.49, 12: 7.13, 13: 7.18, 14: 2.44, 15: 3.58, 16: 4.90, 17: 3.21, 18: 7.78, 19: 11.27, 20: 11.35,
    21: 0.80, 22: 3.31, 23: 9.83, 24: 0.80, 25: 4.61, 26: 5.20, 27: 11.89, 28: 6.30, 29: 13.32, 30: 0.98,
    31: 14.20, 32: 6.13, 33: 0.98, 34: 14.49, 35: 3.14, 36: 12.12, 37: 1.07, 38: 5.14, 39: 5.63, 40: 0.57,
    41: 10.13, 42: 0.90, 43: 1.39, 44: 1.43, 45: 0.51, 46: 10.74, 47: 5.65, 48: 7.38, 49: 1.71, 50: 15.09,
    51: 7.31, 52: 6.93, 53: 10.72, 54: 1.31, 55: 6.45, 56: 2.39, 57: 0.89, 58: 11.06, 59: 8.02, 60: 6.48,
    61: 3.13, 62: 0.53, 63: 7.74
}

I = range(1, 64)   # Görevler
J = range(1, 37)   # Maksimum İstasyon/İşçi sayısı
SCALE = 100
t = {i: int(round(t_raw[i] * SCALE)) for i in t_raw}
P = [(i, i + 1) for i in range(1, 63)] # Ardışık öncelik ilişkisi
BIG_M = sum(t.values())

# =========================================================
# YAN MENÜ (Parametreler)
# =========================================================
with st.sidebar:
    st.header("⚙️ Sistem Parametreleri")
    D_target = st.number_input("Hedef Günlük Üretim", value=32)
    T_shift = st.number_input("Vardiya Süresi (dk)", value=510)
    L_limit = st.number_input("Yürüme Mesafesi Kısıtı (L)", value=4)
    U_limit = st.slider("Maks. Operatör Doluluğu", 0.1, 1.0, 1.0)
    solve_time = st.slider("Hız (Senaryo başı sn)", 2, 20, 5)

# =========================================================
# SOLVER ÇEKİRDEĞİ
# =========================================================
def run_optimization(target_w):
    model = cp_model.CpModel()
    
    # Karar Değişkenleri
    x = {(i, j): model.NewBoolVar(f'x_{i}_{j}') for i in I for j in J}
    y = {(w, j): model.NewBoolVar(f'y_{w}_{j}') for w in J for j in J}
    z = {w: model.NewBoolVar(f'z_{w}') for w in J}
    s = {j: model.NewBoolVar(f's_{j}') for j in J}
    l = {j: model.NewIntVar(0, BIG_M, f'l_{j}') for j in J}
    q = {(w, j): model.NewIntVar(0, BIG_M, f'q_{w}_{j}') for w in J for j in J}
    C = model.NewIntVar(0, BIG_M, 'C')

    # Temel Kısıtlar
    for i in I: model.Add(sum(x[i, j] for j in J) == 1)
    for i, h in P: model.Add(sum(j * x[i, j] for j in J) <= sum(j * x[h, j] for j in J))
    for j in J: model.Add(l[j] == sum(t[i] * x[i, j] for i in I))
    for j in J: model.Add(sum(y[w, j] for w in J) == s[j])
    for w in J: model.Add(sum(y[w, j] for j in J) <= z[w])
    
    # Epsilon Kısıtı: Tam işçi sayısı
    model.Add(sum(z[w] for w in J) == target_w)

    # Çevrim Süresi ve Kapasite Bağlantısı
    for w in J:
        for j in J:
            model.Add(q[w, j] <= l[j])
            model.Add(q[w, j] >= l[j] - BIG_M * (1 - y[w, j]))
            model.Add(q[w, j] <= BIG_M * y[w, j])
        model.Add(sum(q[w, j] for j in J) <= C)
    
    # Üretim Kapasite Kısıtı (U_MAX dahil)
    for w in J:
        model.Add(D_target * sum(q[w, j] for j in J) <= int(round(U_limit * T_shift * SCALE)))

    model.Minimize(C)
    
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(solve_time)
    status = solver.Solve(model)

    if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
        c_min = solver.Value(C) / SCALE
        reachable = T_shift / c_min if c_min > 0 else 0
        open_stations = sum(1 for j in J if solver.Value(s[j]) > 0.5)
        return [f"{c_min:.2f} dk", target_w, open_stations, f"{reachable:.2f} Adet", "Evet" if reachable >= D_target - 0.1 else "Hayır"]
    return ["Çözüm Yok", "-", "-", "-", "Hayır"]

# =========================================================
# ARAYÜZ VE HESAPLAMA
# =========================================================
if st.button("🚀 Tüm Senaryoları Analiz Et (1-36 İşçi)"):
    progress = st.progress(0)
    all_data = []
    
    for w_val in range(1, 37):
        row = run_optimization(w_val)
        all_data.append([w_val] + row)
        progress.progress(w_val / 36)
    
    # Senaryo Analiz Özet Tablosu (Görseldeki formatta)
    st.subheader("📊 Senaryo Analiz Özet Tablosu")
    summary_df = pd.DataFrame(all_data, columns=[
        "Operatör Senaryosu", "Çevrim Süresi (C)", "Kullanılan Op.", 
        "Açık İstasyon", "Ulaşılabilir Üretim", "Hedef Sağlandı mı?"
    ])
    
    # Stil Verme
    def color_target(val):
        color = 'background-color: #d4edda' if val == "Evet" else 'background-color: #f8d7da'
        return color

    st.dataframe(summary_df.style.applymap(color_target, subset=['Hedef Sağlandı mı?']), use_container_width=True, hide_index=True)

    # Öne Çıkan Başarı Mesajı
    success_count = len(summary_df[summary_df["Hedef Sağlandı mı?"] == "Evet"])
    st.info(f"💡 Toplam 36 senaryodan {success_count} tanesi günlük {D_target} adet hedefini karşılamaktadır.")

else:
    st.warning("Hesaplamayı başlatmak için yukarıdaki butona tıklayın. (İşlem süresi yaklaşık 1-2 dakika sürebilir)")
