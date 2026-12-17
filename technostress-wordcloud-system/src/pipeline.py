import io
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

import numpy as np
import pandas as pd

from .nlp_preprocessor import NLPPreprocessor
from .wordcloud_generator import WordCloudGenerator


PREFIX_PATTERN = re.compile(r"^\s*(?:\[(?:q|likert|essay|esai)\]\s*)+", re.IGNORECASE)
ESSAY_PREFIX_PATTERN = re.compile(r"\[(?:essay|esai)\]", re.IGNORECASE)
ESSAY_FALLBACK_PATTERN = re.compile(r"(?<![a-zA-Z])(?:essay|esai|komentar|ulasan)(?![a-zA-Z])", re.IGNORECASE)
LIKERT_EXPLICIT_PATTERN = re.compile(r"\[likert\]", re.IGNORECASE)
Q_PREFIX_PATTERN = re.compile(r"\[q\]", re.IGNORECASE)


def clean_question_label(column_name: str) -> str:
    """Menghapus prefix [Q], [Likert], [Essay] dari nama kolom agar bersih saat ditampilkan."""
    cleaned = PREFIX_PATTERN.sub("", str(column_name)).strip()
    return cleaned if cleaned else str(column_name).strip()


def read_survey_file(file_source: Union[bytes, io.BytesIO, Any], filename: str) -> pd.DataFrame:
    """Membaca file survei berformat CSV, XLSX, atau XLS menjadi DataFrame."""
    source = io.BytesIO(file_source) if isinstance(file_source, (bytes, bytearray)) else file_source
    lower_name = filename.lower()

    if lower_name.endswith((".xlsx", ".xls")):
        try:
            df = pd.read_excel(source)
        except ImportError as exc:
            raise RuntimeError(
                "Library 'openpyxl' belum terpasang untuk membaca file Excel. Jalankan: pip install openpyxl"
            ) from exc
    elif lower_name.endswith(".csv"):
        try:
            df = pd.read_csv(source, sep=None, engine="python", encoding="utf-8-sig")
        except UnicodeDecodeError:
            if hasattr(source, "seek"):
                source.seek(0)
            df = pd.read_csv(source, sep=None, engine="python", encoding="latin-1")
    else:
        raise ValueError(f"Format file tidak didukung: {filename}. Gunakan file CSV, XLSX, atau XLS.")

    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all").reset_index(drop=True)
    return df


class TechnostressPipeline:
    """
    Pipeline analitik Technostress berbasis file CSV/Excel (dan DataFrame).
    Mendukung:
    1. Prefix kolom standar: [Q][Likert] / [Likert] / [Q] untuk skala Likert (1-5: 1 paling jelek, 5 paling bagus),
       dan [Q][Essay] / [Essay] untuk jawaban esai.
    2. Penggunaan kalkulasi & kategori dari file, dengan fallback perhitungan otomatis dari rata-rata Likert jika kosong.
    3. Pemetaan Scatter Plot nilai Likert per pertanyaan (Sumbu X = nilai 1-5, Sumbu Y = pertanyaan).
    4. Ekstraksi NLP/N-gram dan Word Cloud komparatif (Tinggi, Sedang, Rendah, Semua).
    """

    def __init__(self, additional_stopwords: Optional[set] = None):
        self.preprocessor = NLPPreprocessor(additional_stopwords=additional_stopwords)
        self.wc_generator = WordCloudGenerator()

    def normalize_kategori(self, val: Any) -> str:
        """Menstandarkan variasi penulisan kategori ke 'Tinggi', 'Sedang', 'Rendah'."""
        if val is None or (isinstance(val, float) and np.isnan(val)) or not isinstance(val, str):
            return "Sedang"
        val_lower = val.lower().strip()
        if not val_lower:
            return "Sedang"
        if "tinggi" in val_lower:
            return "Tinggi"
        if "rendah" in val_lower:
            return "Rendah"
        if "sedang" in val_lower:
            return "Sedang"
        return val.strip().capitalize()

    def classify_from_stress_score(self, stress_score: float) -> str:
        """Klasifikasi kategori stres dari skor kalkulasi (1.00 - 5.00; makin tinggi makin stres)."""
        if stress_score >= 3.50:
            return "Tinggi"
        if stress_score >= 2.50:
            return "Sedang"
        return "Rendah"

    @staticmethod
    def _to_float(val: Any) -> Optional[float]:
        if val is None or (isinstance(val, float) and np.isnan(val)):
            return None
        try:
            text = str(val).strip().replace(",", ".")
            if not text or text.lower() in {"nan", "none", "null", "-"}:
                return None
            return float(text)
        except (ValueError, TypeError):
            return None

    def _find_column(self, columns: List[str], candidates: List[str]) -> Optional[str]:
        lower_map = {c.lower().strip(): c for c in columns}
        for cand in candidates:
            if cand.lower() in lower_map:
                return lower_map[cand.lower()]
        return None

    def _detect_columns(self, df: pd.DataFrame) -> Dict[str, Any]:
        cols = list(df.columns)
        id_col = self._find_column(cols, ["id", "respondent_id", "no"])
        name_col = self._find_column(cols, ["name", "nama", "nama_siswa"])
        post_date_col = self._find_column(cols, ["post_date", "date", "tanggal", "created_at", "timestamp"])
        kalkulasi_col = self._find_column(cols, ["kalkulasi", "kalkuasi", "score", "skor", "stress_score"])
        kategori_col = self._find_column(cols, ["kategori", "category", "stress_level", "level"])

        reserved = {c for c in [id_col, name_col, post_date_col, kalkulasi_col, kategori_col] if c}

        # Prioritas 1: prefix eksplisit [Essay]/[Esai] dan [Likert] agar tidak tertukar isi kata seperti "desain"
        essay_cols = [
            c for c in cols
            if c not in reserved and ESSAY_PREFIX_PATTERN.search(c)
        ]
        reserved.update(essay_cols)

        likert_cols = [
            c for c in cols
            if c not in reserved and LIKERT_EXPLICIT_PATTERN.search(c)
        ]
        reserved.update(likert_cols)

        # Prioritas 2: fallback nama kolom esai tanpa prefix (mis. essay_1, komentar)
        for c in cols:
            if c not in reserved and ESSAY_FALLBACK_PATTERN.search(c):
                essay_cols.append(c)
                reserved.add(c)

        # Prioritas 3: fallback prefix [Q] tanpa [Likert]/[Essay]
        for c in cols:
            if c not in reserved and Q_PREFIX_PATTERN.search(c):
                likert_cols.append(c)
                reserved.add(c)

        # Prioritas 4: fallback kolom non-standar bernilai numerik 1-5
        if not likert_cols:
            for c in cols:
                if c in reserved:
                    continue
                nums = pd.to_numeric(
                    df[c].astype(str).str.strip().str.replace(",", ".", regex=False),
                    errors="coerce",
                ).dropna()
                if not nums.empty and nums.between(1, 5).all():
                    likert_cols.append(c)

        return {
            "id_col": id_col,
            "name_col": name_col,
            "post_date_col": post_date_col,
            "kalkulasi_col": kalkulasi_col,
            "kategori_col": kategori_col,
            "likert_cols": likert_cols,
            "essay_cols": essay_cols,
        }

    def process_file(
        self,
        file_source: Union[bytes, io.BytesIO, Any],
        filename: str,
        ngram_mode: str = "both",
    ) -> Dict[str, Any]:
        """Membaca file CSV/XLSX/XLS lalu memprosesnya melalui pipeline analitik."""
        try:
            df = read_survey_file(file_source, filename)
        except Exception as exc:
            return {"success": False, "error_message": str(exc)}
        return self.process_dataframe(df, ngram_mode=ngram_mode)

    def process_dataframe(self, df: pd.DataFrame, ngram_mode: str = "both") -> Dict[str, Any]:
        """Memproses DataFrame hasil survei menjadi metrik stres, scatter plot Likert, dan Word Cloud."""
        if df is None or df.empty:
            return {
                "success": False,
                "error_message": "Data kosong atau tidak memuat baris responden.",
            }

        df = df.copy()
        df.columns = [str(c).strip() for c in df.columns]
        detected = self._detect_columns(df)

        id_col = detected["id_col"]
        name_col = detected["name_col"]
        post_date_col = detected["post_date_col"]
        kalkulasi_col = detected["kalkulasi_col"]
        kategori_col = detected["kategori_col"]
        likert_cols = detected["likert_cols"]
        essay_cols = detected["essay_cols"]

        if not likert_cols and not essay_cols and not kalkulasi_col:
            return {
                "success": False,
                "error_message": (
                    "Tidak ditemukan kolom pertanyaan [Q]/[Likert], [Essay], maupun kolom 'kalkulasi'. "
                    "Pastikan format file mengikuti template yang disediakan."
                ),
            }

        can_render_wordcloud = len(essay_cols) > 0
        can_render_scatter = len(likert_cols) > 0

        processed_records = []
        file_kalkulasi_count = 0
        fallback_kalkulasi_count = 0
        default_post_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        for idx, row in df.iterrows():
            rec: Dict[str, Any] = {}
            raw_id = row[id_col] if id_col else None
            raw_name = row[name_col] if name_col else None
            raw_date = row[post_date_col] if post_date_col else None

            rec["id"] = str(raw_id).strip() if pd.notna(raw_id) and str(raw_id).strip() else f"RES-{idx + 1:03d}"
            rec["name"] = str(raw_name).strip() if pd.notna(raw_name) and str(raw_name).strip() else f"Siswa {idx + 1}"
            rec["post_date"] = (
                str(raw_date).strip() if pd.notna(raw_date) and str(raw_date).strip() else default_post_date
            )

            # 1. Ekstrak jawaban skala Likert per pertanyaan (1 = paling jelek, 5 = paling bagus)
            likert_answers: Dict[str, float] = {}
            likert_values: List[float] = []
            for lcol in likert_cols:
                val = self._to_float(row[lcol])
                if val is not None and 1.0 <= val <= 5.0:
                    q_label = clean_question_label(lcol)
                    likert_answers[q_label] = round(val, 2)
                    likert_values.append(val)

            avg_likert = round(float(np.mean(likert_values)), 2) if likert_values else None
            rec["likert_answers"] = likert_answers
            rec["avg_likert"] = avg_likert

            # 2. Kalkulasi & Kategori (gunakan nilai dari file jika ada, fallback otomatis jika kosong)
            file_kalk = self._to_float(row[kalkulasi_col]) if kalkulasi_col else None
            if file_kalk is not None:
                val_kalkulasi = round(file_kalk, 2)
                rec["kalkulasi_source"] = "file"
                file_kalkulasi_count += 1
            elif avg_likert is not None:
                # Skala Likert 1 = paling jelek (stres tinggi), 5 = paling bagus (stres rendah)
                # Konversi ke indeks stres (1-5): 6 - avg_likert
                val_kalkulasi = round(6.0 - avg_likert, 2)
                rec["kalkulasi_source"] = "auto_fallback"
                fallback_kalkulasi_count += 1
            else:
                val_kalkulasi = None
                rec["kalkulasi_source"] = "unavailable"

            raw_kat = row[kategori_col] if kategori_col else None
            has_file_kat = pd.notna(raw_kat) and str(raw_kat).strip() != ""

            if has_file_kat:
                kategori_val = self.normalize_kategori(str(raw_kat))
            elif val_kalkulasi is not None:
                kategori_val = self.classify_from_stress_score(val_kalkulasi)
            else:
                kategori_val = "Belum Diketahui"

            rec["kalkulasi"] = val_kalkulasi
            rec["rounded_scale"] = int(max(1, min(5, round(val_kalkulasi)))) if val_kalkulasi is not None else None
            rec["kategori"] = kategori_val

            # 3. Ekstrak teks esai untuk Word Cloud
            if can_render_wordcloud:
                text_parts = [
                    str(row[ec]).strip()
                    for ec in essay_cols
                    if pd.notna(row[ec]) and str(row[ec]).strip()
                ]
                combined_essay = " ".join(text_parts)
                tokens = self.preprocessor.tokenize(combined_essay)
                ngrams = self.preprocessor.extract_ngrams(tokens, mode=ngram_mode)
                rec["essay_text"] = combined_essay
                rec["tokens"] = tokens
                rec["ngrams"] = ngrams
            else:
                rec["essay_text"] = ""
                rec["tokens"] = []
                rec["ngrams"] = []

            processed_records.append(rec)

        processed_df = pd.DataFrame(processed_records)
        can_render_chart = processed_df["kalkulasi"].notna().any()

        # 4. Analisis Scatter Plot & Statistik per Pertanyaan Likert
        questions_stats: List[Dict[str, Any]] = []
        scatter_points: List[Dict[str, Any]] = []
        scatter_aggregated: List[Dict[str, Any]] = []

        if can_render_scatter:
            for q_idx, lcol in enumerate(likert_cols, start=1):
                q_label = clean_question_label(lcol)
                vals: List[float] = []
                buckets: Dict[int, List[str]] = {1: [], 2: [], 3: [], 4: [], 5: []}

                for _, rec in processed_df.iterrows():
                    val = rec["likert_answers"].get(q_label)
                    if val is None:
                        continue
                    vals.append(val)
                    rounded_v = int(max(1, min(5, round(val))))
                    buckets[rounded_v].append(rec["name"])
                    scatter_points.append(
                        {
                            "question_index": q_idx,
                            "question": q_label,
                            "likert_value": val,
                            "student_id": rec["id"],
                            "student_name": rec["name"],
                            "kategori": rec["kategori"],
                        }
                    )

                total_q = len(vals)
                avg_q = round(float(np.mean(vals)), 2) if total_q else None
                questions_stats.append(
                    {
                        "question_index": q_idx,
                        "column": lcol,
                        "question": q_label,
                        "average_score": avg_q,
                        "min_score": round(float(min(vals)), 2) if total_q else None,
                        "max_score": round(float(max(vals)), 2) if total_q else None,
                        "total_responses": total_q,
                        "distribution": {str(k): len(v) for k, v in buckets.items()},
                    }
                )

                for likert_int in range(1, 6):
                    student_names = buckets[likert_int]
                    if student_names:
                        scatter_aggregated.append(
                            {
                                "question_index": q_idx,
                                "question": q_label,
                                "likert_value": likert_int,
                                "count": len(student_names),
                                "percentage": round(len(student_names) / total_q * 100, 1) if total_q else 0.0,
                                "students": student_names,
                            }
                        )

        lowest_questions = sorted(
            [q for q in questions_stats if q["average_score"] is not None],
            key=lambda x: x["average_score"],
        )

        # 5. Frekuensi Kata untuk Word Cloud
        frequencies: Dict[str, Dict[str, int]] = {"Semua": {}, "Tinggi": {}, "Sedang": {}, "Rendah": {}}
        if can_render_wordcloud:
            frequencies["Semua"] = self.wc_generator.compute_frequencies(processed_df["ngrams"].tolist())
            if can_render_chart:
                for cat in ["Tinggi", "Sedang", "Rendah"]:
                    cat_df = processed_df[processed_df["kategori"] == cat]
                    frequencies[cat] = self.wc_generator.compute_frequencies(cat_df["ngrams"].tolist())

        # 6. Tentukan mode kalkulasi ringkasan
        if file_kalkulasi_count > 0 and fallback_kalkulasi_count == 0:
            kalkulasi_mode = "file"
        elif fallback_kalkulasi_count > 0 and file_kalkulasi_count == 0:
            kalkulasi_mode = "auto_fallback"
        elif file_kalkulasi_count > 0 and fallback_kalkulasi_count > 0:
            kalkulasi_mode = "mixed"
        else:
            kalkulasi_mode = "unavailable"

        summary = {
            "total_records": int(len(processed_df)),
            "can_render_chart": bool(can_render_chart),
            "can_render_scatter": bool(can_render_scatter),
            "can_render_wordcloud": bool(can_render_wordcloud),
            "kalkulasi_mode": kalkulasi_mode,
            "likert_questions_found": [clean_question_label(c) for c in likert_cols],
            "essay_columns_found": [clean_question_label(c) for c in essay_cols],
            "stress_counts": processed_df["kategori"].value_counts().to_dict() if can_render_chart else {},
            "average_score": (
                round(float(processed_df["kalkulasi"].dropna().mean()), 2)
                if can_render_chart and not processed_df["kalkulasi"].dropna().empty
                else None
            ),
            "scale_note": "Skala Likert pertanyaan: 1 = paling jelek/kurang, 5 = paling bagus.",
        }

        return {
            "success": True,
            "summary": summary,
            "processed_df": processed_df,
            "question_analysis": {
                "questions": questions_stats,
                "lowest_questions": lowest_questions,
                "scatter_points": scatter_points,
                "scatter_aggregated": scatter_aggregated,
            },
            "frequencies": frequencies,
        }
