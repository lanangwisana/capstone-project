import altair as alt
import pandas as pd
import streamlit as st

from src.pipeline import TechnostressPipeline
from src.template_builder import generate_template_excel_bytes, get_sample_dataframe

# --- KONFIGURASI HALAMAN STREAMLIT ---
st.set_page_config(
    page_title="Technostress Visual Analytics & Scatter Plot",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- CUSTOM CSS STYLING ---
st.markdown(
    """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', sans-serif;
    }

    .metric-card {
        background: linear-gradient(135deg, rgba(255, 255, 255, 0.05), rgba(255, 255, 255, 0.02));
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 14px;
        padding: 18px 20px;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.04);
    }
    .metric-title {
        font-size: 0.82rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #8892b0;
        margin-bottom: 4px;
    }
    .metric-value {
        font-size: 1.8rem;
        font-weight: 800;
        line-height: 1.2;
    }
    .metric-sub {
        font-size: 0.8rem;
        font-weight: 500;
        margin-top: 4px;
        color: #a0aec0;
    }
</style>
""",
    unsafe_allow_html=True,
)

# --- HEADER ---
st.title("Technostress Visual Analytics, Likert Scatter Plot & Word Cloud")
st.caption(
    "Unggah file survei berformat CSV, XLSX, atau XLS sesuai template (`[Q][Likert]` untuk pertanyaan skala 1-5 "
    "dan `[Q][Essay]` untuk pertanyaan esai). Kolom `kalkulasi` dan `kategori` bersifat opsional (otomatis dihitung jika kosong)."
)

# --- SIDEBAR ---
with st.sidebar:
    st.header("1. Template & Upload File")

    try:
        template_bytes = generate_template_excel_bytes()
        st.download_button(
            label="Unduh Template Excel (.xlsx)",
            data=template_bytes,
            file_name="template_technostress.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    except RuntimeError as exc:
        st.warning(str(exc))

    input_mode = st.radio(
        "Sumber Data:",
        ["Gunakan Data Contoh (25 Siswa)", "Upload File (CSV / XLSX / XLS)"],
    )

    uploaded_file = None
    if input_mode == "Upload File (CSV / XLSX / XLS)":
        uploaded_file = st.file_uploader(
            "Pilih file survei:",
            type=["csv", "xlsx", "xls"],
        )

    st.divider()
    st.header("2. Pengaturan Word Cloud")
    ngram_choice = st.selectbox(
        "Mode N-gram:",
        ["both", "bigram", "unigram"],
        format_func=lambda x: {
            "both": "Gabungan (Kata + Frasa)",
            "bigram": "Frasa 2 Kata (Bigram Saja)",
            "unigram": "Kata Tunggal (Unigram Saja)",
        }[x],
    )
    cloud_theme = st.selectbox(
        "Tema Kanvas Word Cloud:",
        ["white", "#0f172a"],
        format_func=lambda x: "Terang (Putih)" if x == "white" else "Gelap (Dark Slate)",
    )
    max_words = st.slider("Maksimal Kata/Frasa:", min_value=20, max_value=120, value=60, step=10)
    custom_stopwords_input = st.text_input(
        "Stopwords Tambahan (pisah koma):",
        placeholder="contoh: sekolah, kelas",
    )
    custom_stopwords_set = {
        s.strip().lower() for s in custom_stopwords_input.split(",") if s.strip()
    }

# --- EKSEKUSI PIPELINE ---
pipeline = TechnostressPipeline(additional_stopwords=custom_stopwords_set)
result = None

if input_mode == "Gunakan Data Contoh (25 Siswa)":
    result = pipeline.process_dataframe(get_sample_dataframe(), ngram_mode=ngram_choice)
elif uploaded_file is not None:
    result = pipeline.process_file(
        uploaded_file.getvalue(),
        filename=uploaded_file.name,
        ngram_mode=ngram_choice,
    )

if result is None:
    st.info(
        "Silakan unggah file CSV/XLSX/XLS di sidebar (gunakan tombol 'Unduh Template Excel' untuk format standar), "
        "atau pilih 'Gunakan Data Contoh (25 Siswa)' untuk simulasi langsung."
    )
    st.stop()

if not result.get("success", False):
    st.error(result.get("error_message", "Gagal memproses file survei."))
    st.stop()

summary = result["summary"]
processed_df = result["processed_df"]
question_analysis = result["question_analysis"]
freqs = result["frequencies"]

mode_label = {
    "file": "Menggunakan nilai kalkulasi dari file",
    "auto_fallback": "Menggunakan perhitungan otomatis (fallback dari nilai Likert)",
    "mixed": "Campuran (sebagian dari file, sebagian fallback otomatis)",
    "unavailable": "Kalkulasi tidak tersedia",
}.get(summary["kalkulasi_mode"], summary["kalkulasi_mode"])

st.success(
    f"Data berhasil diproses: **{summary['total_records']} siswa** | "
    f"**{len(summary['likert_questions_found'])} pertanyaan Likert** | "
    f"**{len(summary['essay_columns_found'])} kolom esai** | "
    f"Mode kalkulasi: **{mode_label}**"
)

# =============================================================================
# 1. VISUALISASI TINGKAT TECHNOSTRESS SISWA
# =============================================================================
st.subheader("1. Pemetaan Tingkat Technostress Siswa")

if not summary["can_render_chart"]:
    st.warning("Data kalkulasi tidak tersedia dan tidak ada kolom pertanyaan Likert untuk fallback otomatis.")
else:
    total = summary["total_records"]
    counts = summary["stress_counts"]
    high_count = counts.get("Tinggi", 0)
    med_count = counts.get("Sedang", 0)
    low_count = counts.get("Rendah", 0)

    mc1, mc2, mc3, mc4 = st.columns(4)
    with mc1:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-title">Total Responden</div>
                <div class="metric-value" style="color: #6366f1;">{total}</div>
                <div class="metric-sub">Siswa terdaftar</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with mc2:
        high_pct = round(high_count / total * 100, 1) if total else 0
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-title">Stres Tinggi</div>
                <div class="metric-value" style="color: #ef4444;">{high_count}</div>
                <div class="metric-sub" style="color: #f87171;">{high_pct}% (Skala 4-5)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with mc3:
        med_pct = round(med_count / total * 100, 1) if total else 0
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-title">Stres Sedang</div>
                <div class="metric-value" style="color: #3b82f6;">{med_count}</div>
                <div class="metric-sub" style="color: #60a5fa;">{med_pct}% (Skala 3)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with mc4:
        low_pct = round(low_count / total * 100, 1) if total else 0
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-title">Stres Rendah</div>
                <div class="metric-value" style="color: #10b981;">{low_count}</div>
                <div class="metric-sub" style="color: #34d399;">{low_pct}% (Skala 1-2)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")
    chart_df = processed_df.copy()
    chart_df["Label Siswa"] = chart_df["name"] + " (" + chart_df["id"] + ")"

    col_ct1, col_ct2 = st.columns(2)
    with col_ct1:
        sort_order = st.selectbox(
            "Urutkan Siswa Berdasarkan:",
            ["Skor Tertinggi ke Terendah", "Skor Terendah ke Tertinggi", "Berdasarkan Nama Siswa"],
        )
    with col_ct2:
        filter_chart_level = st.multiselect(
            "Filter Kategori:",
            options=["Tinggi", "Sedang", "Rendah"],
            default=["Tinggi", "Sedang", "Rendah"],
        )

    chart_df_filtered = chart_df[chart_df["kategori"].isin(filter_chart_level)]
    if not chart_df_filtered.empty:
        if sort_order == "Skor Tertinggi ke Terendah":
            sort_arg = alt.EncodingSortField(field="kalkulasi", order="descending")
        elif sort_order == "Skor Terendah ke Tertinggi":
            sort_arg = alt.EncodingSortField(field="kalkulasi", order="ascending")
        else:
            sort_arg = alt.EncodingSortField(field="Label Siswa", order="ascending")

        bars = (
            alt.Chart(chart_df_filtered)
            .mark_bar(cornerRadiusTopRight=6, cornerRadiusBottomRight=6)
            .encode(
                x=alt.X("kalkulasi:Q", scale=alt.Scale(domain=[0, 5.2]), title="Skor Kalkulasi Stres (1.00 - 5.00)"),
                y=alt.Y("Label Siswa:N", sort=sort_arg, title=None),
                color=alt.Color(
                    "kategori:N",
                    scale=alt.Scale(
                        domain=["Tinggi", "Sedang", "Rendah"],
                        range=["#ef4444", "#3b82f6", "#10b981"],
                    ),
                    legend=alt.Legend(title="Kategori", orient="top"),
                ),
                tooltip=["Label Siswa", "kategori", "kalkulasi", "kalkulasi_source", "rounded_scale", "post_date"],
            )
        )
        rule_high = alt.Chart(pd.DataFrame({"x": [3.50]})).mark_rule(color="#ef4444", strokeDash=[4, 4]).encode(x="x:Q")
        rule_low = alt.Chart(pd.DataFrame({"x": [2.50]})).mark_rule(color="#10b981", strokeDash=[4, 4]).encode(x="x:Q")
        st.altair_chart((bars + rule_high + rule_low).properties(height=max(320, len(chart_df_filtered) * 22)), use_container_width=True)

st.divider()

# =============================================================================
# 2. SCATTER PLOT NILAI LIKERT PER PERTANYAAN (SUMBU X = LIKERT, SUMBU Y = PERTANYAAN)
# =============================================================================
st.subheader("2. Scatter Plot Nilai Likert per Pertanyaan")
st.caption(
    "Skala Sumbu X: **1 = Paling Jelek / Merasa Kurang** sampai **5 = Paling Bagus**. "
    "Pertanyaan di Sumbu Y diurutkan dari rata-rata skor terendah ke tertinggi agar langsung terlihat area mana yang perlu perhatian."
)

if not summary["can_render_scatter"]:
    st.warning("Tidak ditemukan kolom pertanyaan Likert (`[Q][Likert]` / `[Likert]` / `[Q]`) pada file ini.")
else:
    lowest_q = question_analysis["lowest_questions"]
    agg_rows = question_analysis["scatter_aggregated"]
    q_order = [q["question"] for q in lowest_q]

    if agg_rows:
        agg_df = pd.DataFrame(agg_rows)
        agg_df["daftar_siswa"] = agg_df["students"].apply(
            lambda names: ", ".join(names[:8]) + (f" (+{len(names) - 8} lainnya)" if len(names) > 8 else "")
        )

        avg_df = pd.DataFrame(lowest_q)[["question", "average_score"]]

        scatter_chart = (
            alt.Chart(agg_df)
            .mark_circle(opacity=0.82, stroke="white", strokeWidth=1)
            .encode(
                x=alt.X(
                    "likert_value:Q",
                    scale=alt.Scale(domain=[0.5, 5.5]),
                    axis=alt.Axis(values=[1, 2, 3, 4, 5], title="Nilai Skala Likert (1 = Paling Jelek, 5 = Paling Bagus)"),
                ),
                y=alt.Y(
                    "question:N",
                    sort=q_order,
                    title="Pertanyaan",
                    axis=alt.Axis(labelLimit=420),
                ),
                size=alt.Size("count:Q", scale=alt.Scale(range=[80, 900]), legend=alt.Legend(title="Jumlah Siswa")),
                color=alt.Color(
                    "likert_value:Q",
                    scale=alt.Scale(domain=[1, 3, 5], range=["#ef4444", "#f59e0b", "#10b981"]),
                    legend=None,
                ),
                tooltip=[
                    alt.Tooltip("question:N", title="Pertanyaan"),
                    alt.Tooltip("likert_value:Q", title="Nilai Likert"),
                    alt.Tooltip("count:Q", title="Jumlah Siswa"),
                    alt.Tooltip("percentage:Q", title="Persentase (%)"),
                    alt.Tooltip("daftar_siswa:N", title="Siswa"),
                ],
            )
        )

        avg_markers = (
            alt.Chart(avg_df)
            .mark_point(shape="diamond", size=140, color="#1d4ed8", filled=True)
            .encode(
                x="average_score:Q",
                y=alt.Y("question:N", sort=q_order),
                tooltip=[
                    alt.Tooltip("question:N", title="Pertanyaan"),
                    alt.Tooltip("average_score:Q", title="Rata-rata Skor Likert"),
                ],
            )
        )

        chart_h = max(300, len(q_order) * 65)
        st.altair_chart((scatter_chart + avg_markers).properties(height=chart_h), use_container_width=True)
        st.caption("Keterangan: Lingkaran menunjukkan jumlah siswa yang memilih nilai tersebut; ikon berlian biru menunjukkan rata-rata skor tiap pertanyaan.")

    st.markdown("**Ringkasan Skor per Pertanyaan (Urutan dari Terendah / Paling Kurang)**")
    summary_q_rows = [
        {
            "Pertanyaan": q["question"],
            "Rata-rata (1-5)": q["average_score"],
            "Skala 1": q["distribution"]["1"],
            "Skala 2": q["distribution"]["2"],
            "Skala 3": q["distribution"]["3"],
            "Skala 4": q["distribution"]["4"],
            "Skala 5": q["distribution"]["5"],
            "Total Respon": q["total_responses"],
        }
        for q in lowest_q
    ]
    st.dataframe(pd.DataFrame(summary_q_rows), use_container_width=True, hide_index=True)

st.divider()

# =============================================================================
# 3. WORD CLOUD KOMPARATIF & TOP FRASA
# =============================================================================
st.subheader("3. Word Cloud Komparatif & Top Frasa")

if not summary["can_render_wordcloud"]:
    st.warning("Tidak ditemukan kolom esai (`[Q][Essay]` / `[Essay]`) pada file ini.")
else:
    wc_col1, wc_col2, wc_col3 = st.columns(3)
    for col_ui, cat, label in [
        (wc_col1, "Tinggi", "Stres Tinggi (Keluhan Utama)"),
        (wc_col2, "Sedang", "Stres Sedang"),
        (wc_col3, "Rendah", "Stres Rendah (Pengalaman Positif)"),
    ]:
        with col_ui:
            st.markdown(f"**{label}**")
            cat_freq = freqs.get(cat, {})
            if cat_freq:
                img = pipeline.wc_generator.generate_wordcloud_image(
                    cat_freq, category=cat, max_words=max_words, bg_color=cloud_theme
                )
                if img is not None:
                    st.image(img, use_container_width=True)
                    png_bytes = pipeline.wc_generator.generate_wordcloud_bytes(
                        cat_freq, category=cat, max_words=max_words, bg_color=cloud_theme
                    )
                    if png_bytes:
                        st.download_button(
                            f"Unduh PNG ({cat})",
                            data=png_bytes,
                            file_name=f"wordcloud_{cat.lower()}.png",
                            mime="image/png",
                            key=f"dl_wc_{cat}",
                        )
            else:
                st.info("Belum ada data kata untuk kategori ini.")

    st.markdown("**Top 10 Frasa / Kata Kunci per Kategori**")
    p1, p2, p3 = st.columns(3)
    for col_p, cat, title_p, bar_color in [
        (p1, "Tinggi", "Top Frasa Stres Tinggi", "#ef4444"),
        (p2, "Sedang", "Top Frasa Stres Sedang", "#3b82f6"),
        (p3, "Rendah", "Top Frasa Stres Rendah", "#10b981"),
    ]:
        with col_p:
            st.markdown(f"**{title_p}**")
            df_top = pipeline.wc_generator.get_top_ngrams_df(freqs.get(cat, {}), top_n=10)
            if not df_top.empty:
                c_top = (
                    alt.Chart(df_top)
                    .mark_bar(cornerRadiusTopRight=5, cornerRadiusBottomRight=5)
                    .encode(
                        x=alt.X("Frekuensi:Q", title="Frekuensi"),
                        y=alt.Y("Frasa:N", sort="-x", title=None),
                        color=alt.value(bar_color),
                        tooltip=["Frasa", "Frekuensi"],
                    )
                    .properties(height=250)
                )
                st.altair_chart(c_top, use_container_width=True)
            else:
                st.write("Belum ada data.")

# =============================================================================
# 4. INSPEKSI DATA LENGKAP
# =============================================================================
with st.expander("Inspeksi Data Siswa Terproses"):
    display_cols = [
        c
        for c in ["id", "name", "post_date", "avg_likert", "kalkulasi", "kalkulasi_source", "rounded_scale", "kategori", "essay_text"]
        if c in processed_df.columns
    ]
    st.dataframe(processed_df[display_cols], use_container_width=True, hide_index=True)
