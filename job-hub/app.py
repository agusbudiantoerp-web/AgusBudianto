"""Job Hub — Personal Career & Job Acquisition Platform.
Focus: high-fit roles in mining/operations and construction, plus a clearly
labelled finance/investment transition track. Uses official/public APIs and
search deep-links; it does not scrape sites that prohibit scraping.
"""
from urllib.parse import quote_plus

from io import BytesIO
import re

import pandas as pd
import requests
import streamlit as st

from recommendation_engine import extract_candidate_profile, build_search_queries, rank_jobs, build_career_strategy, rank_candidate_roles, build_candidate_action_plan, build_career_positioning, rank_employer_targets, build_application_brief, assess_career_transition_feasibility, build_recruiter_outreach, build_skill_development_plan, build_application_followup_queue, build_interview_competency_pack
from docx import Document

st.set_page_config(page_title="Job Hub | Agus Budianto", page_icon="💼", layout="wide")
st.markdown("""
<style>
.stApp {
  background: linear-gradient(135deg, #071a3d 0%, #102b55 42%, #355b35 76%, #526b2d 100%);
  background-attachment: fixed;
}
[data-testid="stHeader"] { background: rgba(5, 19, 47, 0.48); }
[data-testid="stSidebar"] { background: linear-gradient(180deg, #071a3d 0%, #183b4b 52%, #405b32 100%); }
[data-testid="stTabs"] {
  width: 100%;
}
[data-testid="stTabs"] [data-baseweb="tab-list"] {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 8px;
  overflow: visible;
  white-space: normal;
  border-bottom: 1px solid rgba(220,255,250,.22);
  padding-bottom: 8px;
}
[data-testid="stTabs"] [data-baseweb="tab"] {
  flex: 0 1 auto;
  min-width: max-content;
  max-width: 100%;
  height: auto;
  white-space: normal;
  border-radius: 9px 9px 0 0;
  padding: 9px 12px;
}
[data-testid="stTabs"] button[role="tab"] {
  color: #f0ffff;
  white-space: normal;
  line-height: 1.25;
  font-size: 0.88rem;
}
@media (max-width: 900px) {
  [data-testid="stTabs"] [data-baseweb="tab"] {
    flex: 1 1 calc(33.333% - 8px);
    min-width: 115px;
    justify-content: center;
  }
}
@media (max-width: 560px) {
  [data-testid="stTabs"] [data-baseweb="tab"] {
    flex: 1 1 calc(50% - 8px);
    min-width: 0;
    padding: 8px 6px;
  }
  [data-testid="stTabs"] button[role="tab"] {
    font-size: 0.78rem;
  }
}
[data-testid="stMetric"], [data-testid="stAlert"], div[data-testid="stExpander"] {
  background-color: rgba(4, 43, 63, 0.30);
  border-radius: 12px;
}
.stButton > button[kind="primary"], .stFormSubmitButton > button {
  background: linear-gradient(90deg, #087f8c, #16a085);
  border: 1px solid rgba(220,255,250,.35);
  color: white;
}
</style>
""", unsafe_allow_html=True)


TIMEOUT = 18
HEADERS = {"User-Agent": "JobHub-CareerAssistant/2.0"}
STATUSES = ["Target", "Applied", "HR Screening", "Interview", "Technical Test", "Offer", "Rejected", "Withdrawn"]
ROLE_PROFILES = {
    "Mining & Operations Leadership": {
        "query": "Mining Manager",
        "queries": ["Mining Manager", "Production Manager Mining", "Mine Superintendent", "Operations Manager Mining"],
        "keywords": ["mining", "mine", "production", "pit", "coal", "operations", "plant", "superintendent", "site manager", "fleet", "hauling"],
        "description": "Jalur dengan kecocokan pengalaman paling kuat: produksi, operasi tambang, dan kepemimpinan lapangan.",
    },
    "Construction & Civil Project Management": {
        "query": "Construction Project Manager",
        "queries": ["Construction Project Manager", "Civil Project Manager", "Construction Manager", "Site Manager"],
        "keywords": ["construction", "civil", "project manager", "site manager", "engineering", "contract", "project control", "infrastructure", "quantity surveyor"],
        "description": "Memanfaatkan pengalaman konstruksi/sipil dan koordinasi pelaksanaan proyek.",
    },
    "Investment & Finance (career transition)": {
        "query": "Investment Analyst",
        "queries": ["Mining Finance Analyst", "Cost Control Analyst", "Project Controls Analyst", "Investment Operations Analyst", "Junior Equity Research Analyst", "Financial Analyst"],
        "keywords": ["investment", "equity research", "financial analyst", "portfolio", "capital market", "valuation", "corporate finance", "research analyst"],
        "description": "Jalur transisi. Prioritaskan associate/junior analyst, investment operations, dan peran yang menerima kandidat lintas industri.",
    },
}

def secret(name: str) -> str:
    try:
        return st.secrets.get(name, "")
    except Exception:
        return ""


def make_row(source, title, company, location, url, date="", salary="", tags=""):
    return {
        "Sumber": source, "Posisi": title or "Tidak disebutkan",
        "Perusahaan": company or "Tidak disebutkan", "Lokasi": location or "Tidak disebutkan",
        "Gaji/Budget": salary or "Tidak dicantumkan", "Tanggal": date or "",
        "Tags": tags or "", "Link": url or "",
    }


@st.cache_data(ttl=900, show_spinner=False)
def fetch_remotive(q):
    response = requests.get(
        "https://remotive.com/api/remote-jobs", params={"search": q},
        headers=HEADERS, timeout=TIMEOUT,
    )
    response.raise_for_status()
    jobs = response.json().get("jobs", [])
    return [make_row("Remotive", j.get("title"), j.get("company_name"),
        j.get("candidate_required_location", "Remote"), j.get("url"),
        (j.get("publication_date") or "")[:10], j.get("salary"),
        ", ".join(j.get("tags", [])[:6])) for j in jobs]


@st.cache_data(ttl=900, show_spinner=False)
def fetch_remoteok(q):
    response = requests.get("https://remoteok.com/api", headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    terms = [w for w in q.lower().split() if len(w) > 2]
    output = []
    for job in response.json()[1:]:
        blob = f"{job.get('position', '')} {' '.join(job.get('tags', []))} {job.get('company', '')}".lower()
        if not terms or any(term in blob for term in terms):
            low, high = job.get("salary_min"), job.get("salary_max")
            salary = f"${low:,}-${high:,}" if low and high else ""
            output.append(make_row("RemoteOK", job.get("position"), job.get("company"),
                job.get("location") or "Remote", job.get("url"),
                (job.get("date") or "")[:10], salary, ", ".join(job.get("tags", [])[:6])))
    return output


@st.cache_data(ttl=900, show_spinner=False)
def fetch_arbeitnow(q):
    response = requests.get("https://www.arbeitnow.com/api/job-board-api",
                            headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    terms = [w for w in q.lower().split() if len(w) > 2]
    output = []
    for job in response.json().get("data", []):
        blob = f"{job.get('title', '')} {' '.join(job.get('tags', []))} {job.get('company_name', '')}".lower()
        if not terms or any(term in blob for term in terms):
            output.append(make_row("Arbeitnow", job.get("title"), job.get("company_name"),
                job.get("location"), job.get("url"), "", "",
                ", ".join(job.get("tags", [])[:6])))
    return output


@st.cache_data(ttl=900, show_spinner=False)
def fetch_jooble(q, loc, key):
    response = requests.post(
        f"https://jooble.org/api/{key}",
        json={"keywords": q, "location": loc}, headers=HEADERS, timeout=TIMEOUT,
    )
    response.raise_for_status()
    return [make_row("Jooble", j.get("title"), j.get("company"), j.get("location"),
        j.get("link"), (j.get("updated") or "")[:10], j.get("salary"), j.get("type"))
        for j in response.json().get("jobs", [])]


@st.cache_data(ttl=900, show_spinner=False)
def fetch_freelancer(q, token):
    """Fetch up to 100 active Freelancer projects for one keyword query."""
    headers = dict(HEADERS)
    if token:
        headers["freelancer-oauth-v1"] = token
    params = {"limit": 100, "compact": "true", "job_details": "true"}
    if q and q.strip():
        params["query"] = q.strip()
    response = requests.get(
        "https://www.freelancer.com/api/projects/0.1/projects/active/",
        params=params, headers=headers, timeout=TIMEOUT,
    )
    response.raise_for_status()
    payload = response.json() or {}
    result = payload.get("result", {}) or {}
    projects = result.get("projects", []) or []
    output = []
    for project in projects:
        budget = project.get("budget", {}) or {}
        currency = (project.get("currency") or {}).get("sign", "$")
        minimum, maximum = budget.get("minimum"), budget.get("maximum")
        salary = f"{currency}{minimum if minimum is not None else '?'}-{currency}{maximum if maximum is not None else '?'}"
        seo_url = project.get("seo_url")
        project_id = project.get("id")
        link = (f"https://www.freelancer.com/projects/{seo_url}" if seo_url
                else f"https://www.freelancer.com/projects/{project_id}" if project_id else "https://www.freelancer.com/search/projects/")
        skills = project.get("jobs", []) or []
        if isinstance(skills, dict):
            skills = list(skills.values())
        tags = ", ".join(x.get("name", "") for x in skills[:8] if isinstance(x, dict) and x.get("name"))
        posted = project.get("submitdate") or project.get("time_submitted") or ""
        posted_text = str(posted)[:10] if posted else ""
        output.append(make_row("Freelancer", project.get("title"), "Client", "Remote",
            link, posted_text, salary, tags))
    return output


def search_links(q, loc):
    keyword, place = quote_plus(q), quote_plus(loc)
    return {
        "LinkedIn": f"https://www.linkedin.com/jobs/search/?keywords={keyword}&location={place}",
        "JobStreet": f"https://id.jobstreet.com/id/jobs?keywords={keyword}&where={place}",
        "Indeed": f"https://id.indeed.com/jobs?q={keyword}&l={place}",
        "Glints": f"https://glints.com/id/opportunities/jobs/explore?keyword={keyword}",
        "Kalibrr": f"https://www.kalibrr.com/job-board/te/{keyword}",
        "Google Jobs": f"https://www.google.com/search?q={keyword}+lowongan+{place}&ibp=htl;jobs",
    }


def fit_score(record, keywords):
    title = str(record.get("Posisi", "")).lower()
    tags = str(record.get("Tags", "")).lower()
    company = str(record.get("Perusahaan", "")).lower()
    title_hits = [word for word in keywords if word in title]
    tag_hits = [word for word in keywords if word in tags]
    company_hits = [word for word in keywords if word in company]
    score = min(100, len(set(title_hits)) * 18 + len(set(tag_hits)) * 8 + len(set(company_hits)) * 3)
    return score


def extract_cv_text(upload):
    """Extract text from PDF, DOCX, or TXT without storing the original file."""
    name = upload.name.lower()
    raw = upload.getvalue()
    if name.endswith(".txt"):
        return raw.decode("utf-8", errors="replace")
    if name.endswith(".docx"):
        document = Document(BytesIO(raw))
        paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                paragraphs.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(paragraphs)
    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader
            reader = PdfReader(BytesIO(raw))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except ImportError:
            raise ValueError("Pembaca PDF belum terpasang. Tambahkan pypdf ke requirements.txt.")
    raise ValueError("Format file belum didukung. Gunakan PDF, DOCX, atau TXT.")


def call_ai(system_prompt, user_prompt, api_key, model="openai/gpt-oss-20b"):
    """Groq OpenAI-compatible API integration for Job Hub AI features."""
    if not api_key:
        raise ValueError("GROQ_API_KEY belum diatur di Streamlit Secrets.")
    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": model, "temperature": 0.3,
              "messages": [{"role": "system", "content": system_prompt},
                           {"role": "user", "content": user_prompt}]},
        timeout=60,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


def keyword_match(text, keywords):
    lower = text.lower()
    return [word for word in keywords if word.lower() in lower]



def run_cv_job_search(candidate_profile, preferred_track, finder_location,
                      preference_weights, finder_sources, jooble_key, fl_token):
    """Search CV-derived role queries across selected sources and rank the results."""
    queries = build_search_queries(candidate_profile, preferred_track, max_queries=8,
                                   priority_weights=preference_weights)
    fetchers = {
        "Jooble": lambda q: fetch_jooble(q, finder_location, jooble_key),
        "Remotive": lambda q: fetch_remotive(q),
        "RemoteOK": lambda q: fetch_remoteok(q),
        "Arbeitnow": lambda q: fetch_arbeitnow(q),
        "Freelancer": lambda q: fetch_freelancer(q, fl_token),
    }
    collected, errors = [], []
    for source in finder_sources:
        if source == "Jooble" and not jooble_key:
            errors.append("Jooble: dilewati karena JOOBLE_API_KEY belum diatur.")
            continue
        source_count = 0
        for search_query in queries:
            try:
                batch = fetchers[source](search_query)
                collected.extend(batch)
                source_count += len(batch)
            except Exception as exc:
                errors.append(f"{source} · {search_query}: {type(exc).__name__} — {exc}")
        if source == "Freelancer" and source_count == 0:
            try:
                fallback = fetch_freelancer("", fl_token)
                collected.extend(fallback)
                if fallback:
                    errors.append("Freelancer: pencarian spesifik kosong; proyek terbaru ditambahkan sebagai alternatif.")
            except Exception as exc:
                errors.append(f"Freelancer · proyek terbaru: {type(exc).__name__} — {exc}")
    if collected:
        unique = pd.DataFrame(collected).drop_duplicates(subset=["Posisi", "Perusahaan", "Link"])
        results = pd.DataFrame(rank_jobs(unique.to_dict("records"), candidate_profile,
                                          preferred_track, finder_location, preference_weights))
    else:
        results = pd.DataFrame()
    return results, errors, queries


def init_state():
    if "job_results" not in st.session_state:
        st.session_state.job_results = pd.DataFrame()
    if "cv_text" not in st.session_state:
        st.session_state.cv_text = ""
    if "application_tracker" not in st.session_state:
        st.session_state.application_tracker = pd.DataFrame(columns=[
            "Posisi", "Perusahaan", "Lokasi", "Sumber", "Status", "Tanggal Lamar",
            "Kontak/HR", "Tindak Lanjut", "Tanggal Tindak Lanjut", "Prioritas",
            "Catatan", "Link",
        ])
    else:
        tracker_columns = ["Tanggal Tindak Lanjut", "Prioritas", "Catatan"]
        for column in tracker_columns:
            if column not in st.session_state.application_tracker.columns:
                st.session_state.application_tracker[column] = ""


init_state()
st.title("💼 Job Hub")
st.caption("Personal Career & Job Acquisition Platform · Agus Budianto")
st.markdown("Temukan peluang yang relevan, prioritaskan lamaran, dan pantau proses rekrutmen dalam satu workspace.")

with st.sidebar:
    st.header("🎯 Target karier")
    track = st.selectbox("Jalur karier", list(ROLE_PROFILES), index=0)
    profile = ROLE_PROFILES[track]
    st.caption(profile["description"])
    query = st.text_input("Kata kunci lowongan", value=profile["query"])
    location = st.text_input("Lokasi", value="Indonesia")
    sources = st.multiselect(
        "Sumber API", ["Remotive", "RemoteOK", "Arbeitnow", "Jooble", "Freelancer"],
        default=["Jooble", "Remotive", "RemoteOK", "Freelancer"],
        help="Jooble paling relevan untuk pencarian lokal jika API key sudah diisi.",
    )
    jooble_key = st.text_input("Jooble API key", value=secret("JOOBLE_API_KEY"), type="password")
    fl_token = st.text_input("Freelancer OAuth token (opsional)", value=secret("FREELANCER_OAUTH_TOKEN"), type="password")
    search_button = st.button("🔎 Cari lowongan", type="primary", use_container_width=True)
    st.caption("Data API di-cache 15 menit. Situs yang tidak menyediakan API dibuka melalui pencarian resmi.")


PSYCHOMETRIC_BANK = {
    "Numerical Reasoning": [
        {"q":"Produksi meningkat dari 800 ton menjadi 1.000 ton. Berapa persen kenaikannya?","o":["20%","25%","30%","15%"],"a":1,"e":"(1.000 − 800) ÷ 800 × 100% = 25%."},
        {"q":"Biaya proyek Rp240 juta. Jika 15% digunakan untuk mobilisasi, berapa nilainya?","o":["Rp24 juta","Rp30 juta","Rp36 juta","Rp42 juta"],"a":2,"e":"15% × Rp240 juta = Rp36 juta."},
        {"q":"Rasio alat produktif dan standby adalah 4:1. Jika total 25 unit, berapa unit produktif?","o":["5","15","20","21"],"a":2,"e":"Total bagian 5; produktif = 4/5 × 25 = 20 unit."},
    ],
    "Verbal Reasoning": [
        {"q":"Pernyataan: Semua supervisor wajib mengikuti briefing keselamatan. Budi adalah supervisor. Kesimpulan yang tepat?","o":["Budi mungkin ikut briefing","Budi wajib ikut briefing","Semua peserta briefing adalah supervisor","Tidak dapat disimpulkan"],"a":1,"e":"Kesimpulan langsung dari aturan umum dan identitas Budi."},
        {"q":"Pilih kata yang paling dekat maknanya dengan 'efisien'.","o":["Boros","Tepat guna","Lambat","Kompleks"],"a":1,"e":"Efisien berarti mencapai hasil dengan penggunaan sumber daya yang tepat."},
        {"q":"Teks: Perusahaan menunda proyek karena hasil inspeksi belum memenuhi standar. Alasan penundaan adalah…","o":["Anggaran habis","Inspeksi belum memenuhi standar","Tim tidak hadir","Permintaan klien berubah"],"a":1,"e":"Jawaban harus mengikuti informasi eksplisit pada teks."},
    ],
    "Logical & Abstract Reasoning": [
        {"q":"Deret: 3, 6, 12, 24, … Angka berikutnya?","o":["30","36","42","48"],"a":3,"e":"Setiap angka dikalikan 2."},
        {"q":"Deret huruf: A, C, F, J, O, … Huruf berikutnya?","o":["S","T","U","V"],"a":2,"e":"Lompatan bertambah: +2, +3, +4, +5, lalu +6 = U."},
        {"q":"Semua alat A adalah alat B. Tidak ada alat B yang rusak. Kesimpulan?","o":["Sebagian A rusak","Tidak ada A yang rusak","Semua yang tidak rusak adalah A","Tidak dapat disimpulkan"],"a":1,"e":"Karena A termasuk B dan B tidak ada yang rusak, A juga tidak rusak."},
    ],
    "Data Interpretation": [
        {"q":"Output tiga shift: 120, 150, dan 180 ton. Berapa rata-rata output per shift?","o":["140 ton","145 ton","150 ton","160 ton"],"a":2,"e":"(120 + 150 + 180) ÷ 3 = 150 ton."},
        {"q":"Target bulanan 2.000 unit, realisasi 1.800 unit. Berapa pencapaian target?","o":["80%","85%","90%","95%"],"a":2,"e":"1.800 ÷ 2.000 × 100% = 90%."},
        {"q":"Downtime turun dari 10 jam menjadi 7 jam. Berapa penurunan relatif?","o":["20%","25%","30%","35%"],"a":2,"e":"(10 − 7) ÷ 10 × 100% = 30%."},
    ],
    "Attention to Detail": [
        {"q":"Pilih kode yang identik dengan: MX-7081-BQ","o":["MX-7081-BQ","MX-7801-BQ","MX-7081-B0","MX-708I-BQ"],"a":0,"e":"Periksa urutan digit dan perbedaan huruf I dengan angka 1."},
        {"q":"Berapa banyak angka 7 pada deret 177270717?","o":["3","4","5","6"],"a":2,"e":"Angka 7 muncul lima kali."},
        {"q":"Pilih pasangan yang berbeda.","o":["AB-119-X","AB-119-X","AB-191-X","AB-119-X"],"a":2,"e":"Hanya opsi ketiga yang menukar urutan angka 1 dan 9."},
    ],
    "Situational Judgement": [
        {"q":"Anda menemukan risiko keselamatan yang dapat menghentikan operasi. Apa tindakan terbaik?","o":["Mengabaikan agar target tercapai","Menghentikan aktivitas berisiko sesuai prosedur, mengamankan area, dan melapor","Menunggu pergantian shift","Menyalahkan operator"],"a":1,"e":"Utamakan keselamatan, kendalikan risiko, dokumentasikan, dan eskalasi sesuai prosedur."},
        {"q":"Deadline proyek terancam karena keterlambatan material. Langkah awal paling tepat?","o":["Mengubah laporan agar terlihat sesuai jadwal","Memetakan dampak, opsi mitigasi, dan mengomunikasikan rencana kepada pihak terkait","Menyalahkan pemasok di grup umum","Mengurangi inspeksi kualitas"],"a":1,"e":"Keputusan profesional didasarkan pada fakta, mitigasi, dan komunikasi."},
        {"q":"Atasan meminta angka laporan diubah tanpa bukti pendukung. Apa respons terbaik?","o":["Mengikuti instruksi tanpa catatan","Menolak dengan emosi","Meminta dasar data, menjaga integritas laporan, dan eskalasi melalui jalur yang tepat","Menghapus seluruh laporan"],"a":2,"e":"Jaga akurasi dan integritas data serta gunakan jalur eskalasi."},
    ],
    "Spatial & Mechanical Reasoning": [
        {"q":"Sebuah roda gigi A berputar searah jarum jam dan bersinggungan langsung dengan roda gigi B. Ke arah mana B berputar?","o":["Searah jarum jam","Berlawanan arah jarum jam","Tidak bergerak","Arah tidak dapat ditentukan"],"a":1,"e":"Dua roda gigi yang bersinggungan langsung berputar berlawanan arah."},
        {"q":"Sebuah benda menghadap utara. Benda diputar 90° searah jarum jam, lalu 180° berlawanan arah jarum jam. Kini menghadap ke arah…","o":["Utara","Timur","Selatan","Barat"],"a":3,"e":"Utara → timur → barat setelah putaran 180° berlawanan arah jarum jam."},
        {"q":"Jika satu katrol tetap hanya mengubah arah tarikan tanpa mengurangi beban ideal, keuntungan mekanisnya adalah…","o":["0,5","1","2","4"],"a":1,"e":"Katrol tetap ideal mengubah arah gaya; keuntungan mekanisnya 1."},
    ],
    "Work Sample & Prioritization": [
        {"q":"Anda menerima tiga tugas: insiden keselamatan aktif, laporan rutin tenggat besok, dan rapat mingguan. Prioritas pertama?","o":["Rapat mingguan","Laporan rutin","Tangani dan eskalasi insiden keselamatan","Tunggu instruksi"],"a":2,"e":"Risiko keselamatan yang aktif harus ditangani terlebih dahulu."},
        {"q":"Data produksi harian berbeda antara laporan dispatcher dan sistem fleet. Langkah pertama?","o":["Pilih angka yang lebih tinggi","Telusuri sumber, definisi, waktu pencatatan, dan rekonsiliasi data","Rata-ratakan tanpa pemeriksaan","Hapus salah satu laporan"],"a":1,"e":"Validasi sumber dan definisi sebelum menetapkan angka resmi."},
        {"q":"Biaya proyek melewati anggaran. Informasi awal paling penting untuk dianalisis?","o":["Warna dashboard","Varians terhadap anggaran, penyebab, komitmen biaya, dan proyeksi akhir","Jumlah halaman laporan","Nama pembuat spreadsheet"],"a":1,"e":"Analisis varians dan forecast membantu mengidentifikasi penyebab serta dampak."},
    ],
}


def _mcq(q, o, a, e):
    return {"q": q, "o": o, "a": a, "e": e}


def expand_psychometric_bank():
    extra = {}
    extra["Numerical Reasoning"] = []
    for i in range(22):
        base=400+i*35; pct=10+(i%5)*5; gain=base*pct//100; total=base+gain
        extra["Numerical Reasoning"].append(_mcq(
            "Volume awal {:,} unit meningkat {}%. Berapa volume akhirnya?".format(base,pct),
            ["{:,}".format(total-20),"{:,}".format(total),"{:,}".format(total+20),"{:,}".format(total+40)],1,
            "{} × {}% = {}; hasil akhir {:,} unit.".format(base,pct,gain,total)))
    vocab=[
      ("akurat",["Tepat","Lambat","Rumit","Boros"],0,"Akurat berarti tepat."),
      ("konsisten",["Berubah-ubah","Ajeg","Tertunda","Terbatas"],1,"Konsisten berarti tetap atau ajeg."),
      ("mitigasi",["Meningkatkan risiko","Mengurangi dampak risiko","Menunda proyek","Menambah biaya"],1,"Mitigasi mengurangi kemungkinan atau dampak risiko."),
      ("transparan",["Tertutup","Terbuka dan jelas","Tidak pasti","Sementara"],1,"Transparan berarti terbuka dan jelas."),
      ("prioritas",["Hal yang didahulukan","Hal yang diabaikan","Pekerjaan tambahan","Hasil akhir"],0,"Prioritas adalah hal yang didahulukan."),
      ("signifikan",["Tidak penting","Bermakna atau cukup besar","Sangat singkat","Tidak relevan"],1,"Signifikan berarti cukup berarti."),
      ("objektif",["Berdasarkan fakta","Berdasarkan emosi","Berpihak","Tidak lengkap"],0,"Objektif berarti berdasarkan fakta."),
      ("adaptif",["Kaku","Mudah menyesuaikan diri","Selalu menolak","Tidak terencana"],1,"Adaptif berarti mampu menyesuaikan diri."),
      ("efektif",["Mencapai tujuan","Menghabiskan sumber daya","Memperlambat proses","Mengulang kesalahan"],0,"Efektif berarti berhasil mencapai tujuan."),
      ("validasi",["Menghapus data","Memeriksa keabsahan","Mengganti target","Membuat asumsi"],1,"Validasi memeriksa keabsahan."),
      ("delegasi",["Pelimpahan tugas dan wewenang","Penghapusan jabatan","Penundaan keputusan","Penambahan rapat"],0,"Delegasi adalah pelimpahan tugas dan wewenang.")]
    extra["Verbal Reasoning"]=[_mcq('Makna paling dekat dari kata "'+v[0]+'" adalah…',v[1],v[2],v[3]) for v in [vocab[i%len(vocab)] for i in range(22)]]
    extra["Logical & Abstract Reasoning"]=[]
    for i in range(22):
        start=2+i; step=3+(i%6); ans=start+4*step
        extra["Logical & Abstract Reasoning"].append(_mcq(
          "Deret: {}, {}, {}, {}, … Angka berikutnya?".format(start,start+step,start+2*step,start+3*step),
          [str(ans-step),str(ans),str(ans+step),str(ans+2*step)],1,
          "Pola bertambah tetap sebesar {}; hasilnya {}.".format(step,ans)))
    extra["Data Interpretation"]=[]
    for i in range(22):
        target=500+i*50; pct=60+(i%5)*5; actual=target*pct//100
        extra["Data Interpretation"].append(_mcq(
          "Target {} unit dan realisasi {} unit. Berapa persentase pencapaian?".format(target,actual),
          [str(pct-10)+"%",str(pct)+"%",str(pct+5)+"%",str(pct+10)+"%"],1,
          "{} ÷ {} × 100% = {}%.".format(actual,target,pct)))
    extra["Attention to Detail"]=[]
    for i in range(22):
        code="Q{}-M{}-XZ".format(120+i,31+i)
        extra["Attention to Detail"].append(_mcq("Pilih kode yang identik dengan "+code+".",
          ["Q{}-M{}-XZ".format(120+i,32+i),code,"Q{}-M{}-ZX".format(120+i,31+i),"O{}-M{}-XZ".format(120+i,31+i)],1,
          "Kode yang identik adalah {}; periksa setiap karakter.".format(code)))
    sjt=[
      ("Tim melewati prosedur keselamatan untuk mengejar target.",["Membiarkan","Hentikan tindakan tidak aman dan laporkan sesuai prosedur","Menegur dengan emosi","Mengubah catatan"],1,"Kendalikan risiko dan eskalasi secara profesional."),
      ("Klien mengubah ruang lingkup proyek.",["Setujui tanpa analisis","Evaluasi dampak biaya/waktu dan dokumentasikan persetujuan","Tolak semua perubahan","Lembur tanpa batas"],1,"Perubahan memerlukan analisis dan change control."),
      ("Dua anggota tim berselisih.",["Membiarkan","Dengar kedua pihak dan sepakati tindakan berbasis fakta","Memihak senior","Hentikan proyek"],1,"Mediasi berbasis fakta menjaga produktivitas."),
      ("Anda menemukan kesalahan pada laporan terkirim.",["Sembunyikan","Verifikasi, koreksi transparan, dan beri tahu penerima","Hapus sumber","Tunggu ditanya"],1,"Koreksi cepat menjaga integritas."),
      ("Pemasok menawarkan hadiah pribadi saat tender.",["Terima","Tolak/laporkan sesuai kebijakan konflik kepentingan","Minta lebih banyak","Ubah skor"],1,"Jaga independensi evaluasi dan patuhi etika.")]
    extra["Situational Judgement"]=[_mcq("Situasi {}: {} Apa respons terbaik?".format(i+1,sjt[i%5][0]),sjt[i%5][1],sjt[i%5][2],sjt[i%5][3]) for i in range(22)]
    spatial=[
      ("Dua roda gigi bersentuhan. Jika roda pertama searah jarum jam, roda kedua bergerak…",["Searah jarum jam","Berlawanan arah jarum jam","Vertikal","Diam"],1,"Roda gigi eksternal bersinggungan berputar berlawanan arah."),
      ("Menghadap utara lalu berputar 90° searah jarum jam. Arah akhir…",["Barat","Timur","Selatan","Utara"],1,"Utara berputar 90° searah jarum jam menjadi timur."),
      ("Benda diputar 180°. Sisi atas akan…",["Tetap di atas","Menghadap bawah","Menghadap kanan","Menghadap kiri"],1,"Rotasi 180° membalik orientasi atas dan bawah."),
      ("Pada tuas kelas satu, titik tumpu berada…",["Di antara beban dan kuasa","Di ujung beban","Di ujung kuasa","Di luar tuas"],0,"Titik tumpu berada di antara beban dan kuasa."),
      ("Keuntungan mekanis katrol bergerak tunggal ideal adalah…",["1","2","3","4"],1,"Dua segmen tali menopang beban; keuntungan mekanis ideal 2.")]
    extra["Spatial & Mechanical Reasoning"]=[_mcq("Soal {}. ".format(i+1)+spatial[i%5][0],spatial[i%5][1],spatial[i%5][2],spatial[i%5][3]) for i in range(22)]
    work=[
      ("Ada insiden keselamatan, presentasi besok, dan rapat rutin.",["Ikuti rapat","Pastikan korban tertangani dan insiden dilaporkan","Buat presentasi","Tunda semua"],1,"Keselamatan dan respons insiden didahulukan."),
      ("Tiga tugas penting memiliki tenggat berdekatan.",["Kerjakan yang mudah","Nilai urgensi, dampak, dependensi, lalu komunikasikan urutan","Pilih acak","Kerjakan sekaligus"],1,"Prioritas mempertimbangkan urgensi, dampak, dan dependensi."),
      ("Data dua departemen tidak cocok.",["Pilih angka tertinggi","Samakan definisi, periode, sumber lalu rekonsiliasi","Ambil rata-rata","Hapus data"],1,"Rekonsiliasi memerlukan definisi dan sumber konsisten."),
      ("Tugas di luar kewenangan berisiko tinggi diberikan.",["Langsung lakukan","Klarifikasi risiko dan minta otorisasi","Alihkan diam-diam","Abaikan"],1,"Pekerjaan berisiko memerlukan kewenangan dan otorisasi jelas."),
      ("Anggaran menunjukkan pembengkakan biaya.",["Sembunyikan varians","Periksa realisasi, komitmen, penyebab, dan proyeksi akhir","Hentikan pencatatan","Salahkan tim"],1,"Analisis varians dan forecast menjadi dasar tindakan.")]
    extra["Work Sample & Prioritization"]=[_mcq("Simulasi kerja {}: {} Tindakan terbaik?".format(i+1,work[i%5][0]),work[i%5][1],work[i%5][2],work[i%5][3]) for i in range(22)]
    tpa=[]
    for i in range(25):
        if i%5==0:
            x=4+i; days=6+(i%4)*2
            tpa.append(_mcq("Jika {} pekerja menyelesaikan tugas dalam {} hari, berapa hari diperlukan {} pekerja dengan produktivitas sama?".format(x,days,x*2),
              [str(days*2),str(days),str(days//2),str(days*3)],2,"Jumlah pekerja dua kali lipat, waktu menjadi setengah: {} hari.".format(days//2)))
        elif i%5==1:
            a=2+i; d=2+(i%7); ans=a+4*d
            tpa.append(_mcq("Lanjutkan deret: {}, {}, {}, {}, …".format(a,a+d,a+2*d,a+3*d),
              [str(ans-d),str(ans),str(ans+d),str(ans+2*d)],1,"Pola bertambah {}; hasilnya {}.".format(d,ans)))
        elif i%5==2:
            tpa.append(_mcq("Dokter : Rumah sakit = Guru : …",["Sekolah","Bandara","Pasar","Pelabuhan"],0,"Dokter bekerja di rumah sakit; guru bekerja di sekolah."))
        elif i%5==3:
            tpa.append(_mcq("Semua analis membaca data. Sebagian pembaca data bekerja di lapangan. Kesimpulan pasti…",
              ["Semua analis di lapangan","Sebagian analis pasti di lapangan","Semua analis membaca data","Tidak ada analis membaca data"],2,"Hanya pernyataan bahwa semua analis membaca data dijamin premis."))
        else:
            n=12+i
            tpa.append(_mcq("Berapakah 25% dari {}?".format(n*4),[str(n-2),str(n),str(n+2),str(n*2)],1,"25% adalah seperempat; {} ÷ 4 = {}.".format(n*4,n)))
    extra["TPA (Tes Potensi Akademik)"]=tpa
    mathq=[
      ("Jika 3x + 5 = 20, nilai x…",["3","5","7","8"],1,"3x = 15 sehingga x = 5."),
      ("Luas persegi panjang 12 cm × 5 cm…",["17 cm²","34 cm²","60 cm²","120 cm²"],2,"Luas = 12 × 5 = 60 cm²."),
      ("Pecahan sederhana dari 0,75…",["1/2","2/3","3/4","4/5"],2,"0,75 = 75/100 = 3/4."),
      ("Rata-rata 6, 8, 10, 12…",["8","9","10","11"],1,"Jumlah 36 dibagi 4 = 9."),
      ("Jika 2:5 = x:20, nilai x…",["4","6","8","10"],2,"x = 2 × 20 ÷ 5 = 8.")]
    langq=[
      ("Kalimat efektif adalah…",["Para siswa-siswa belajar","Rapat membahas rencana kerja tahunan","Demi untuk mencapai target","Ia naik ke atas"],1,"Kalimat efektif hemat kata dan jelas."),
      ("Antonim optimistis…",["Percaya diri","Pesimistis","Realistis","Antusias"],1,"Pesimistis adalah lawan optimistis."),
      ("Ide pokok paragraf berisi…",["Gagasan utama","Contoh tambahan","Kutipan penutup","Data sampingan"],0,"Ide pokok merangkum inti paragraf."),
      ("Kata baku yang tepat…",["Resiko","Aktifitas","Analisis","Ijin"],2,"Bentuk baku adalah analisis."),
      ("Kata hubung sebab…",["Namun","Karena","Meskipun","Sedangkan"],1,"Karena menyatakan sebab.")]
    engq=[
      ("Choose the correct sentence.",["She work every day.","She works every day.","She working every day.","She are work every day."],1,"Simple present untuk she memakai verb + s."),
      ("The past form of go is…",["Goed","Gone","Went","Going"],2,"Bentuk lampau go adalah went."),
      ("Synonym of reliable…",["Trustworthy","Careless","Weak","Temporary"],0,"Reliable berarti dapat dipercaya."),
      ("They have lived here ___ 2020.",["for","since","during","at"],1,"Since digunakan untuk titik awal waktu."),
      ("Plural of analysis…",["Analysises","Analyses","Analysis","Analys"],1,"Bentuk jamak analysis adalah analyses.")]
    sci=[
      ("Satuan SI untuk gaya…",["Joule","Watt","Newton","Pascal"],2,"Gaya diukur dalam newton."),
      ("Tumbuhan membuat makanan melalui…",["Respirasi","Fotosintesis","Evaporasi","Fermentasi"],1,"Fotosintesis menggunakan energi cahaya."),
      ("Planet terdekat dari Matahari…",["Venus","Bumi","Merkurius","Mars"],2,"Merkurius paling dekat dengan Matahari."),
      ("Perubahan cair menjadi gas…",["Kondensasi","Membeku","Menguap","Menyublim"],2,"Penguapan mengubah cair menjadi gas."),
      ("Organ utama pemompa darah…",["Paru-paru","Jantung","Ginjal","Hati"],1,"Jantung memompa darah ke seluruh tubuh.")]
    pools=[mathq,langq,engq,sci]
    extra["Kemampuan Akademik"]=[_mcq("Materi {} — ".format(["Matematika","Bahasa Indonesia","Bahasa Inggris","Sains"][i%4])+pools[i%4][(i//4)%5][0],
      pools[i%4][(i//4)%5][1],pools[i%4][(i//4)%5][2],pools[i%4][(i//4)%5][3]) for i in range(25)]
    for category, questions in extra.items():
        if category not in PSYCHOMETRIC_BANK:
            PSYCHOMETRIC_BANK[category]=[]
        PSYCHOMETRIC_BANK[category].extend(questions)
    for category in list(PSYCHOMETRIC_BANK):
        PSYCHOMETRIC_BANK[category]=PSYCHOMETRIC_BANK[category][:25]

expand_psychometric_bank()


def add_specialized_psychometric_tests():
    iq=[]
    for i in range(25):
        if i%5==0:
            a,d=3+i,2+i%7; ans=a+4*d
            iq.append(_mcq("Deret: {}, {}, {}, {}, ...".format(a,a+d,a+2*d,a+3*d),
                [str(ans-d),str(ans),str(ans+d),str(ans+2*d)],1,
                "Pola bertambah tetap {}; suku berikutnya {}.".format(d,ans)))
        elif i%5==1:
            a,r=2+i,2+i%3; ans=a*r**4
            iq.append(_mcq("Deret geometri: {}, {}, {}, {}, ...".format(a,a*r,a*r*r,a*r*r*r),
                [str(ans//r),str(ans),str(ans*r),str(ans+1)],1,
                "Setiap suku dikalikan {}; hasil berikutnya {}.".format(r,ans)))
        elif i%5==2:
            iq.append(_mcq("Semua supervisor mengikuti briefing. Rudi adalah supervisor. Kesimpulan pasti…",
                ["Rudi mengikuti briefing","Semua peserta briefing supervisor","Rudi adalah manajer","Tidak dapat disimpulkan"],0,
                "Rudi termasuk kelompok supervisor sehingga wajib mengikuti briefing."))
        elif i%5==3:
            n=10+i; out=n*30
            iq.append(_mcq("3 mesin menghasilkan {} unit dalam 2 jam. Berapa hasil 6 mesin dalam 2 jam pada laju sama?".format(out),
                [str(out),str(out*2),str(out*3),str(out//2)],1,
                "Jumlah mesin dua kali lipat; output menjadi {} × 2 = {}.".format(out,out*2)))
        else:
            iq.append(_mcq("Analogi: Kompas : Arah = Termometer : ...",["Kecepatan","Suhu","Berat","Jarak"],1,
                "Kompas menunjukkan arah; termometer mengukur suhu."))

    eq_situations=[
        "Menerima kritik di depan tim","Usulan Anda ditolak dalam rapat","Rekan tampak murung dan menarik diri",
        "Anda membuat kesalahan yang berdampak pada tim","Dua anggota tim berselisih","Target berubah mendadak dan tim panik",
        "Klien mengirim pesan bernada kasar","Rekan mendapat promosi yang Anda inginkan","Anda harus menyampaikan kabar buruk",
        "Anda terlalu lelah untuk keputusan penting","Bawahan mengulangi kesalahan","Ide Anda dipotong saat rapat",
        "Kolega kewalahan dengan beban kerja","Mendapat tugas yang belum pernah dilakukan","Tim tidak setuju dengan keputusan Anda",
        "Merasa iri atas keberhasilan rekan","Bawahan berbagi masalah pribadi","Beberapa tugas mendesak datang bersamaan",
        "Tim gagal mencapai target","Berbeda pendapat dengan atasan","Candaan Anda menyinggung rekan",
        "Memberi umpan balik kinerja yang kurang","Kondisi lapangan mengubah rencana kerja","Anggota tim keberatan atas pembagian tugas",
        "Merasa tertekan menjelang tenggat"
    ]
    eq_options=["Bereaksi spontan dan menyalahkan orang lain","Mengenali emosi, mendengar pihak terkait, lalu merespons dengan tenang","Menghindari masalah dan tidak berkomunikasi","Mempermalukan pihak lain"]
    eq_explanations=[
        "Kesadaran diri, empati, regulasi emosi, dan komunikasi asertif membantu respons yang konstruktif.",
        "Mendengar dan meminta kejelasan membantu mengelola emosi serta mengubah situasi menjadi solusi.",
        "Empati dimulai dengan mendengarkan tanpa membuat asumsi tentang keadaan orang lain.",
        "Akuntabilitas dan kesadaran diri membangun kepercayaan serta memperbaiki dampak kesalahan.",
        "Objektivitas dan komunikasi terbuka membantu menyelesaikan konflik secara profesional."
    ]
    eq=[_mcq("Situasi EQ {}: {}. Respons terbaik?".format(i+1,q),eq_options,1,eq_explanations[i%5]) for i,q in enumerate(eq_situations)]

    sq_situations=[
        "Diminta mengabaikan prosedur keselamatan demi target","Menemukan angka laporan yang tidak akurat",
        "Keberhasilan pribadi bertentangan dengan keselamatan tim","Pemasok memberi hadiah saat tender",
        "Tim memiliki latar belakang yang beragam","Anda dapat mengambil kredit kerja orang lain",
        "Penghematan berpotensi menurunkan mutu","Rekan diperlakukan tidak adil","Operasi berdampak pada lingkungan",
        "Memilih jalan pintas atau proses yang dapat diaudit","Pekerjaan terasa kehilangan makna",
        "Keputusan berdampak pada keluarga pekerja","Rekan meminta menutupi pelanggaran","Anda memperoleh kewenangan lebih besar",
        "Keputusan mayoritas dapat merugikan kelompok kecil","Gagal mencapai tujuan penting",
        "Program sosial hanya untuk pencitraan","Berbeda prinsip kerja dengan kolega","Melihat risiko sebelum terjadi insiden",
        "Diminta menjanjikan sesuatu yang tidak dapat dipenuhi","Sumber daya terbatas untuk dua kebutuhan",
        "Dikritik karena perilaku tidak sesuai nilai","Target tercapai dengan mengorbankan istirahat tim",
        "Ada kesempatan membantu masyarakat sekitar","Mengambil keputusan sulit dengan dampak luas"
    ]
    sq_options=["Memilih keuntungan pribadi atau hasil sesaat","Memegang integritas, mempertimbangkan dampak, dan bertindak transparan","Menyembunyikan fakta agar tidak dimintai tanggung jawab","Menghindari keputusan"]
    sq_explanations=[
        "Integritas berarti konsisten pada nilai meski ada tekanan.",
        "Kejujuran dan akuntabilitas menuntut fakta yang benar serta proses transparan.",
        "Tanggung jawab mempertimbangkan dampak keputusan terhadap orang lain.",
        "Keadilan dan independensi harus dijaga dari konflik kepentingan.",
        "Kepedulian mempertimbangkan martabat manusia, dampak sosial, dan keberlanjutan."
    ]
    sq=[_mcq("Situasi SQ {}: {}. Pilihan paling bertanggung jawab?".format(i+1,q),sq_options,1,sq_explanations[i%5]) for i,q in enumerate(sq_situations)]

    pauli=[]
    for i in range(25):
        a=17+i*3; b=26+(i*7%31); ans=(a+b)%10
        pauli.append(_mcq("Pauli latihan {}: angka satuan dari {} + {} adalah…".format(i+1,a,b),
            [str((ans+2)%10),str(ans),str((ans+5)%10),str((ans+8)%10)],1,
            "{} + {} = {}; angka satuannya {}.".format(a,b,a+b,ans)))

    solids=[]
    for i in range(25):
        n=i+2
        if i%5==0:
            v=n**3
            solids.append(_mcq("Kubus memiliki rusuk {} cm. Berapa volumenya?".format(n),[str(n*n),str(v),str(6*n*n),str(4*n)],1,
                "Volume kubus = s³ = {}³ = {} cm³.".format(n,v)))
        elif i%5==1:
            p,l,t=n,n+2,n+3; v=p*l*t
            solids.append(_mcq("Balok berukuran {} × {} × {} cm. Berapa volumenya?".format(p,l,t),[str(p*l),str(2*(p*l+p*t+l*t)),str(v),str(p+l+t)],2,
                "Volume balok = p × l × t = {} × {} × {} = {} cm³.".format(p,l,t,v)))
        elif i%5==2:
            r=n; v=3.14*r*r*5
            solids.append(_mcq("Tabung berjari-jari {} cm dan tinggi 5 cm. Dengan π=3,14, volumenya…".format(r),
                ["{:.2f}".format(v),"{:.2f}".format(3.14*r*5),"{:.2f}".format(2*3.14*r*5),"{:.2f}".format(3.14*r*r)],0,
                "Volume tabung = πr²t = 3,14 × {}² × 5 = {:.2f} cm³.".format(r,v)))
        elif i%5==3:
            solids.append(_mcq("Rumus volume bola berjari-jari r adalah…",["4πr²","πr²t","4/3 πr³","1/3 πr²t"],2,
                "Volume bola = 4/3 × π × r³."))
        else:
            v=n*n*(n+3)/3
            solids.append(_mcq("Limas alas persegi sisi {} cm dan tinggi {} cm. Volumenya…".format(n,n+3),
                [str(n*n*(n+3)),str(v),str(2*n*(n+3)),str(n*n*3)],1,
                "Volume limas = 1/3 × luas alas × tinggi = 1/3 × {}² × {} = {} cm³.".format(n,n+3,v)))

    PSYCHOMETRIC_BANK["IQ Test (Penalaran Umum)"]=iq
    PSYCHOMETRIC_BANK["EQ Test (Kecerdasan Emosional)"]=eq
    PSYCHOMETRIC_BANK["SQ Test (Kecerdasan Spiritual & Nilai)"]=sq
    PSYCHOMETRIC_BANK["Pauli Test (Aritmetika & Ketelitian)"]=pauli
    PSYCHOMETRIC_BANK["Pemahaman Bangun Ruang"]=solids


add_specialized_psychometric_tests()


def add_industry_assessment_banks():
    # Advanced, role-relevant case questions; calculations use transparent assumptions.
    mining = [
        ("Produksi aktual 8.400 bcm dari rencana 9.000 bcm. Berapa pencapaian rencana?",["90%","92%","93,3%","96%"],2,"8.400 ÷ 9.000 × 100% = 93,3%."),
        ("Pit menghasilkan 120.000 ton waste dan 40.000 ton ore. Berapa stripping ratio (waste:ore)?",["2:1","3:1","4:1","5:1"],1,"Stripping ratio = 120.000 ÷ 40.000 = 3:1."),
        ("Alat tersedia 20 jam dari 24 jam kalender. Physical availability-nya?",["80,0%","83,3%","85,0%","90,0%"],1,"PA = 20 ÷ 24 × 100% = 83,3%."),
        ("Excavator berproduksi 7 jam dari 10 jam available. Utilization terhadap available time?",["60%","65%","70%","75%"],2,"Utilization = 7 ÷ 10 × 100% = 70%."),
        ("Konsumsi solar 18.000 liter untuk 6.000 bcm. Fuel ratio?",["2,0 L/bcm","2,5 L/bcm","3,0 L/bcm","3,5 L/bcm"],2,"Fuel ratio = 18.000 ÷ 6.000 = 3,0 liter/bcm."),
        ("Biaya penambangan Rp4,8 miliar untuk 160.000 ton. Cost per ton?",["Rp25.000","Rp28.000","Rp30.000","Rp32.000"],2,"Rp4,8 miliar ÷ 160.000 ton = Rp30.000/ton."),
        ("Kadar head 1,20%, recovery 85%, feed 10.000 ton. Perkiraan logam terkandung yang pulih?",["85 ton","96 ton","102 ton","120 ton"],2,"10.000 × 1,20% × 85% = 102 ton logam."),
        ("Ore mined 50.000 ton dengan kadar 1,0%; setelah dilution 10% material barren masuk. Kadar campuran mendekati…",["0,80%","0,91%","1,00%","1,10%"],1,"Asumsi tonase barren 10% dari ore: 50.000 × 1% ÷ 55.000 = 0,91%."),
        ("Haul truck cycle time naik dari 30 menjadi 36 menit. Dampak teoritis terhadap trip per jam?",["Turun 10%","Turun 16,7%","Turun 20%","Naik 20%"],1,"Trip/jam berbanding terbalik dengan cycle time: 30/36 = 83,3%, turun 16,7%."),
        ("Dua sumber data produksi berbeda 4%. Langkah supervisor paling tepat?",["Pilih angka tertinggi","Rekonsiliasi definisi, cut-off, alat ukur, dan sumber transaksi","Rata-ratakan langsung","Hapus catatan yang berbeda"],1,"Rekonsiliasi sumber dan cut-off sebelum angka disahkan."),
        ("Terjadi near miss di area loading tanpa cedera. Tindakan awal terbaik?",["Tidak perlu dicatat","Amankan bahaya, laporkan, investigasi penyebab, dan tetapkan kontrol","Tunggu insiden berulang","Cari orang untuk dihukum"],1,"Near miss adalah sinyal risiko; kendalikan bahaya dan lakukan pembelajaran."),
        ("Rencana produksi naik 15%, tetapi kapasitas hauling tetap. Risiko utama yang perlu diuji?",["Warna dashboard","Kecukupan fleet, cycle time, antrean, jalan angkut, dan jam kerja","Jumlah rapat","Format laporan"],1,"Kapasitas sistem hauling dan bottleneck menentukan kemampuan menaikkan produksi."),
        ("Downtime tak terencana 12 jam dari 200 scheduled hours. Unscheduled downtime rate?",["4%","5%","6%","8%"],2,"12 ÷ 200 × 100% = 6%."),
        ("Ore stockpile awal 8.000 ton, masuk 12.000 ton, terkirim 15.500 ton. Stok akhir?",["3.500 ton","4.000 ton","4.500 ton","5.000 ton"],2,"8.000 + 12.000 − 15.500 = 4.500 ton, sebelum penyesuaian survey."),
        ("Operator meminta melanjutkan kerja saat visibility haul road di bawah batas aman. Respons?",["Lanjut dengan kecepatan tinggi","Hentikan/ubah operasi sesuai prosedur visibility dan lakukan penilaian ulang","Ikuti target produksi","Serahkan keputusan tanpa kontrol"],1,"Kontrol risiko kritis dan standar site mengalahkan tekanan target."),
        ("Produktivitas excavator 900 bcm per jam, bekerja 7 jam efektif. Output shift?",["5.300 bcm","6.000 bcm","6.300 bcm","6.900 bcm"],2,"900 × 7 = 6.300 bcm."),
        ("Target availability 90%, aktual 84%. Gap terhadap target adalah…",["4 percentage points","5 percentage points","6 percentage points","6% relatif"],2,"Selisih 90% − 84% = 6 percentage points."),
        ("Grade control menunjukkan kadar lebih rendah dari model. Keputusan awal paling kuat?",["Mengubah angka model","Validasi sampling, QA/QC, batas ore-waste, dan pemetaan geologi","Mengirim seluruh material ke plant","Mengabaikan hasil assay"],1,"Pastikan validitas data dan kontrol grade sebelum keputusan penambangan."),
        ("Biaya aktual Rp33.000/ton dibanding budget Rp30.000/ton. Cost overrun relatif?",["8%","10%","12%","15%"],1,"(33.000 − 30.000) ÷ 30.000 = 10%."),
        ("Maintenance backlog kritis meningkat. Indikator paling berguna untuk prioritas?",["Jumlah email","Criticality aset, risiko kegagalan, dampak produksi, dan lead time suku cadang","Urutan nama teknisi","Usia spreadsheet"],1,"Prioritas berbasis risiko aset dan konsekuensi kegagalan."),
        ("Curah hujan tinggi diprediksi pada area disposal. Tindakan perencanaan terbaik?",["Tidak mengubah rencana","Evaluasi geoteknik, drainase, akses, kapasitas, dan trigger penghentian","Menaikkan kecepatan dump truck","Menghapus inspeksi"],1,"Kondisi disposal memerlukan kontrol geoteknik dan air yang terencana."),
        ("Rekonsiliasi survey menunjukkan volume aktual lebih rendah 7% dari dispatch. Fokus investigasi?",["Mengubah target","Survey method, swell factor, payload, waktu cut-off, dan material movement","Menilai penampilan operator","Mengabaikan selisih"],1,"Telusuri perbedaan metode ukur dan asumsi volume serta transaksi."),
        ("Satu unit kritis berulang kali gagal. Analisis yang paling tepat?",["Ganti operator otomatis","RCA dengan histori failure, duty cycle, kondisi operasi, dan maintenance","Tunda perbaikan","Hanya tambah inspeksi visual"],1,"Root cause analysis menguji penyebab sistemik, bukan langsung menyalahkan individu."),
        ("Jika target ore 24.000 ton/hari dan realisasi 21.600 ton/hari, kekurangan tonase?",["1.200 ton","1.800 ton","2.400 ton","2.600 ton"],2,"24.000 − 21.600 = 2.400 ton/hari."),
        ("Manajer meminta laporan produksi ditutup sebelum data timbang diverifikasi. Sikap profesional?",["Tutup dengan angka perkiraan tanpa label","Laporkan status provisional, jelaskan gap, dan finalisasi setelah validasi","Sesuaikan angka ke target","Hilangkan catatan ketidakpastian"],1,"Bedakan data provisional dan final; transparansi menjaga integritas pelaporan.")
    ]
    construction = [
        ("Volume beton slab 20 m × 12 m × 0,15 m. Kebutuhan teoritis?",["30 m³","32 m³","36 m³","40 m³"],2,"Volume = 20 × 12 × 0,15 = 36 m³, belum termasuk waste allowance."),
        ("Produktivitas tim 48 m² dalam 6 jam. Laju per jam?",["6 m²/jam","7 m²/jam","8 m²/jam","9 m²/jam"],2,"48 ÷ 6 = 8 m²/jam."),
        ("Anggaran pekerjaan Rp2 miliar; earned value Rp800 juta dan actual cost Rp1 miliar. CPI?",["0,80","0,90","1,00","1,25"],0,"CPI = EV/AC = 800/1.000 = 0,80; biaya kurang efisien."),
        ("PV Rp900 juta dan EV Rp810 juta. SPI?",["0,85","0,90","1,00","1,11"],1,"SPI = EV/PV = 810/900 = 0,90; progres tertinggal dari rencana."),
        ("Pekerjaan terpasang 1.200 m² dari total 1.500 m². Progress fisik?",["75%","80%","85%","90%"],1,"1.200 ÷ 1.500 × 100% = 80%."),
        ("RAB item 500 m³ beton @Rp1,2 juta/m³. Nilai anggaran?",["Rp500 juta","Rp550 juta","Rp600 juta","Rp650 juta"],2,"500 × Rp1,2 juta = Rp600 juta."),
        ("Kebutuhan besi 12 m per batang; total panjang 1.080 m. Batang teoritis?",["80","85","90","95"],2,"1.080 ÷ 12 = 90 batang, belum termasuk waste dan sambungan."),
        ("Dinding 10 m × 3 m memiliki bukaan 2 m × 1 m. Luas bersih?",["26 m²","27 m²","28 m²","29 m²"],2,"Luas bersih = 30 − 2 = 28 m²."),
        ("Kontraktor mengajukan variation order 8% dari kontrak Rp15 miliar. Nilai VO?",["Rp900 juta","Rp1,0 miliar","Rp1,2 miliar","Rp1,5 miliar"],2,"8% × Rp15 miliar = Rp1,2 miliar."),
        ("Keterlambatan material kritis 10 hari pada jalur kritis. Dampak paling mungkin?",["Tidak ada dampak otomatis","Tanggal selesai berpotensi mundur kecuali recovery/float tersedia","Biaya pasti turun","Mutu otomatis meningkat"],1,"Aktivitas jalur kritis dapat menggeser tanggal selesai bila tidak ada mitigasi."),
        ("Inspeksi menemukan tulangan tidak sesuai shop drawing sebelum pengecoran. Tindakan?",["Tetap cor agar jadwal terjaga","Issue NCR/hold point, koreksi, dan inspeksi ulang sebelum cor","Tutup dengan beton tambahan","Ubah gambar tanpa persetujuan"],1,"Jangan menutup pekerjaan yang belum memenuhi persyaratan; lakukan koreksi dan verifikasi."),
        ("Biaya aktual Rp1,08 miliar untuk earned value Rp900 juta. CPI?",["0,75","0,83","0,90","1,20"],1,"CPI = 900/1.080 = 0,833; dibulatkan 0,83."),
        ("Dari 40 pekerja, 5 tidak hadir. Tingkat kehadiran?",["82,5%","85%","87,5%","90%"],2,"(40 − 5) ÷ 40 × 100% = 87,5%."),
        ("Excavation 600 m³ diselesaikan 4 hari oleh 2 excavator. Produktivitas rata-rata per excavator per hari?",["60 m³","70 m³","75 m³","80 m³"],2,"600 ÷ (4 × 2) = 75 m³ per excavator per hari."),
        ("Kebutuhan cash proyek minggu depan tinggi, tetapi progress claim belum disetujui. Risiko utama?",["Risiko likuiditas/cash flow","Risiko kurs saja","Tidak ada risiko","Hanya risiko mutu"],0,"Pengeluaran mendahului penerimaan dapat menimbulkan tekanan modal kerja."),
        ("Kualitas beton tidak mencapai kuat tekan spesifikasi. Langkah pertama?",["Menerima tanpa evaluasi","Review hasil uji, sampling, curing, batch record, dan instruksi engineer","Menambah beban struktur","Menghapus hasil uji"],1,"Evaluasi bukti mutu dan prosedur teknis sebelum keputusan remedial."),
        ("Rencana 30 hari: 900 m pipa; realisasi 720 m. Varians kuantitas?",["120 m","150 m","180 m","200 m"],2,"900 − 720 = 180 m di bawah rencana."),
        ("Jika biaya material naik 6% dari Rp750 juta, tambahan biaya?",["Rp35 juta","Rp40 juta","Rp45 juta","Rp50 juta"],2,"6% × Rp750 juta = Rp45 juta."),
        ("Dua aktivitas dapat berjalan paralel, masing-masing 5 dan 7 hari. Durasi minimum bila tanpa ketergantungan?",["5 hari","7 hari","10 hari","12 hari"],1,"Aktivitas paralel selesai mengikuti durasi terpanjang, yaitu 7 hari."),
        ("Pekerja masuk ruang terbatas tanpa gas test dan izin kerja. Tindakan?",["Biarkan jika berpengalaman","Hentikan akses, amankan area, lakukan gas test dan permit sesuai prosedur","Minta bekerja cepat","Cukup gunakan masker biasa"],1,"Ruang terbatas memerlukan kontrol izin, pengujian atmosfer, dan rencana penyelamatan."),
        ("Subkontraktor mengklaim 100% progress, tetapi bukti ukur menunjukkan 85%. Respons?",["Setujui untuk menjaga hubungan","Verifikasi quantity bersama, dokumentasikan, dan bayar sesuai progress tervalidasi","Bayar penuh lalu koreksi nanti","Tolak semua klaim tanpa pemeriksaan"],1,"Pembayaran harus berbasis pengukuran dan bukti yang dapat diaudit."),
        ("Estimasi biaya akhir (EAC) sederhana jika BAC Rp10 miliar dan CPI 0,8 adalah…",["Rp8 miliar","Rp10 miliar","Rp12,5 miliar","Rp15 miliar"],2,"EAC = BAC/CPI = Rp10 miliar/0,8 = Rp12,5 miliar."),
        ("Pekerjaan atap dijadwalkan saat angin melebihi batas aman site. Prioritas?",["Kejar pekerjaan sebelum hujan","Tunda pekerjaan di ketinggian sesuai batas cuaca dan evaluasi ulang","Kurangi jumlah pekerja saja","Lepas pengaman agar cepat"],1,"Kondisi cuaca dapat menjadi trigger penghentian kerja berisiko tinggi."),
        ("Dokumen as-built berbeda dari kondisi terpasang. Tindakan terbaik?",["Biarkan untuk serah terima","Lakukan redline, verifikasi lapangan, dan update as-built terkendali","Ubah kondisi lapangan tanpa persetujuan","Hapus revisi"],1,"As-built harus merefleksikan kondisi aktual dan melalui kontrol dokumen."),
        ("Rencana mutu proyek memiliki hold point sebelum pengecoran. Maknanya?",["Pekerjaan boleh lanjut tanpa inspeksi","Pekerjaan tidak boleh lanjut sebelum inspeksi/persetujuan yang ditetapkan","Hanya formalitas dokumentasi","Pemeriksaan setelah beton mengeras"],1,"Hold point adalah titik wajib verifikasi sebelum tahap berikutnya.")
    ]
    investment = [
        ("Pendapatan Rp500 miliar dan HPP Rp350 miliar. Gross profit margin?",["20%","25%","30%","35%"],2,"Gross profit = 500 − 350 = 150; margin = 150/500 = 30%."),
        ("EBIT Rp90 miliar dari revenue Rp600 miliar. EBIT margin?",["10%","12%","15%","18%"],2,"EBIT margin = 90/600 = 15%."),
        ("Aset lancar Rp240 miliar dan liabilitas lancar Rp160 miliar. Current ratio?",["1,2x","1,5x","1,8x","2,0x"],1,"Current ratio = 240/160 = 1,5x."),
        ("Utang berbunga Rp300 miliar dan ekuitas Rp500 miliar. Debt-to-equity?",["0,4x","0,5x","0,6x","0,8x"],2,"D/E = 300/500 = 0,6x."),
        ("Laba bersih Rp48 miliar dan rata-rata ekuitas Rp400 miliar. ROE?",["8%","10%","12%","14%"],2,"ROE = 48/400 = 12%."),
        ("EBITDA Rp120 miliar dan EV Rp900 miliar. EV/EBITDA?",["6,5x","7,0x","7,5x","8,0x"],2,"EV/EBITDA = 900/120 = 7,5x."),
        ("Harga saham Rp1.500 dan EPS Rp150. P/E ratio?",["8x","9x","10x","12x"],2,"P/E = harga/EPS = 1.500/150 = 10x."),
        ("Arus kas operasi Rp100 miliar, capex Rp35 miliar. Free cash flow sederhana?",["Rp55 miliar","Rp60 miliar","Rp65 miliar","Rp75 miliar"],2,"FCF sederhana = CFO − capex = Rp65 miliar."),
        ("Persediaan naik Rp20 miliar sementara penjualan tetap. Dampak umum pada CFO, ceteris paribus?",["CFO naik Rp20 miliar","CFO turun Rp20 miliar","Tidak berdampak","Laba bersih otomatis turun"],1,"Kenaikan persediaan menyerap kas/modal kerja sehingga mengurangi CFO."),
        ("Revenue naik 10%, tetapi piutang naik 35%. Sinyal yang perlu diperiksa?",["Kualitas penagihan dan pengakuan pendapatan","Pasti peningkatan margin","Pasti penurunan utang","Tidak ada risiko"],0,"Pertumbuhan piutang jauh lebih cepat dari penjualan perlu diuji terhadap collection dan kualitas revenue."),
        ("Nilai kini Rp100 juta diterima 1 tahun lagi, discount rate 10%. Present value?",["Rp80,0 juta","Rp90,9 juta","Rp100 juta","Rp110 juta"],1,"PV = 100/(1+10%) = Rp90,91 juta."),
        ("Perusahaan memiliki EBITDA Rp200 miliar dan multiple wajar 6x. Estimasi EV?",["Rp1,0 triliun","Rp1,1 triliun","Rp1,2 triliun","Rp1,4 triliun"],2,"EV indikatif = EBITDA × multiple = 200 × 6 = Rp1,2 triliun."),
        ("Market cap Rp4 triliun dan laba bersih Rp400 miliar. P/E?",["8x","9x","10x","12x"],2,"P/E = 4 triliun/400 miliar = 10x."),
        ("Bunga utang Rp30 miliar dan EBIT Rp120 miliar. Interest coverage?",["2x","3x","4x","5x"],2,"Interest coverage = EBIT/beban bunga = 120/30 = 4x."),
        ("Perusahaan mencatat laba bersih positif tetapi CFO negatif dua tahun. Analisis awal?",["Abaikan karena laba positif","Periksa modal kerja, piutang, persediaan, kualitas laba, dan pembayaran","Anggap pasti fraud","Beli saham otomatis"],1,"Perbedaan laba dan kas perlu direkonsiliasi sebelum menilai kualitas earnings."),
        ("Harga beli saham Rp1.000, harga jual Rp1.100, dividen Rp20. Total return sebelum biaya?",["10%","11%","12%","15%"],2,"Return = (1.100 − 1.000 + 20)/1.000 = 12%."),
        ("Portofolio 60% aset A return 10% dan 40% aset B return 5%. Return tertimbang?",["6%","7%","8%","9%"],2,"0,6 × 10% + 0,4 × 5% = 8%."),
        ("Saham turun 20%. Kenaikan yang dibutuhkan untuk kembali ke harga awal?",["20%","22,5%","25%","30%"],2,"Dari 80 ke 100 perlu kenaikan 20/80 = 25%."),
        ("Net debt Rp600 miliar dan EBITDA Rp150 miliar. Net debt/EBITDA?",["2x","3x","4x","5x"],2,"600/150 = 4x; interpretasi harus dibandingkan dengan covenant dan karakter bisnis."),
        ("Biaya ekuitas 14%, biaya utang setelah pajak 8%, bobot ekuitas 60%, utang 40%. WACC sederhana?",["9,6%","10,8%","11,6%","12,4%"],2,"WACC = 60%×14% + 40%×8% = 11,6%."),
        ("Dalam DCF, terminal value sangat dominan terhadap EV. Risiko utama?",["Tidak ada risiko","Valuasi sangat sensitif terhadap asumsi terminal growth dan discount rate","DCF selalu salah","Cash flow tidak relevan"],1,"Terminal value yang dominan membuat hasil sensitif pada asumsi jangka panjang."),
        ("Perusahaan membukukan penjualan besar kepada satu pelanggan dengan piutang jatuh tempo lama. Risiko yang perlu diuji?",["Konsentrasi pelanggan dan recoverability piutang","Hanya risiko kurs","Pasti peningkatan kas","Tidak relevan"],0,"Konsentrasi dan umur piutang dapat memengaruhi kualitas pendapatan dan risiko kredit."),
        ("ROE naik karena ekuitas turun tajam akibat buyback, sementara laba tetap. Interpretasi?",["Operasi pasti membaik","ROE dapat naik secara mekanis; analisis profitabilitas dan leverage secara terpisah","Risiko pasti turun","Revenue otomatis naik"],1,"ROE dipengaruhi laba dan basis ekuitas; kenaikan tidak selalu berarti operasi membaik."),
        ("Harga obligasi fixed coupon umumnya bagaimana saat yield pasar naik?",["Naik","Turun","Tetap","Menjadi nol"],1,"Harga obligasi dan yield bergerak berlawanan arah, ceteris paribus."),
        ("Sebelum merekomendasikan saham, data keuangan kuartalan ternyata sudah usang. Tindakan terbaik?",["Gunakan saja tanpa catatan","Tandai data stale, cari laporan terbaru, dan tahan kesimpulan sampai tervalidasi","Isi angka dengan estimasi pribadi","Abaikan tanggal data"],1,"Disiplin tanggal data dan validasi sumber merupakan bagian dari investment governance.")
    ]
    for name, rows in [
        ("Mining Operations – Advanced Assessment", mining),
        ("Construction Project – Advanced Assessment", construction),
        ("Investment & Financial Analysis – Advanced Assessment", investment),
    ]:
        PSYCHOMETRIC_BANK[name] = [_mcq(q, opts, ans, exp) for q, opts, ans, exp in rows]


add_industry_assessment_banks()


tab_search, tab_freelance, tab_cv, tab_cv_jobs, tab_match, tab_letter, tab_interview, tab_psych, tab_tracker, tab_dashboard, tab_strategy = st.tabs(["🔎 Pencarian", "🌍 Freelancer", "📄 AI CV Analyzer", "🧠 CV Job Finder", "🎯 AI Job Matching", "✉️ Cover Letter", "🎤 Interview Prep", "🧩 Psikotes", "📌 Tracker", "📊 Pipeline Dashboard", "🧭 Strategi"])

with tab_search:
    st.subheader("Pencarian lintas sumber")
    st.write(f"**Target saat ini:** {track}")
    st.caption("Untuk mempercepat hasil, cari satu jabatan spesifik terlebih dahulu. Ulangi dengan kata kunci jabatan terkait.")
    link_cols = st.columns(3)
    for index, (name, url) in enumerate(search_links(query, location).items()):
        link_cols[index % 3].link_button(name, url, use_container_width=True)

    if search_button:
        collected, errors = [], []
        fetchers = {
            "Remotive": lambda: fetch_remotive(query),
            "RemoteOK": lambda: fetch_remoteok(query),
            "Arbeitnow": lambda: fetch_arbeitnow(query),
            "Jooble": lambda: fetch_jooble(query, location, jooble_key) if jooble_key else (_ for _ in ()).throw(ValueError("Tambahkan Jooble API key di Secrets atau sidebar.")),
            "Freelancer": lambda: fetch_freelancer(query, fl_token),
        }
        with st.spinner("Mengambil lowongan dari sumber yang dipilih..."):
            for source in sources:
                if source == "Freelancer":
                    # Search several role-specific phrases instead of one narrow query.
                    freelancer_queries = list(dict.fromkeys(
                        [query] + profile.get("queries", [])
                    ))[:7]
                    freelancer_count = 0
                    for search_query in freelancer_queries:
                        try:
                            batch = fetch_freelancer(search_query, fl_token)
                            collected.extend(batch)
                            freelancer_count += len(batch)
                        except Exception as exc:
                            errors.append(f"Freelancer · {search_query}: {type(exc).__name__} — {exc}")
                    # If targeted phrases return nothing, show the newest public projects.
                    if freelancer_count == 0:
                        try:
                            latest_batch = fetch_freelancer("", fl_token)
                            collected.extend(latest_batch)
                            if latest_batch:
                                st.info("Freelancer: kata kunci spesifik tidak menemukan proyek; ditampilkan proyek terbaru sebagai alternatif.")
                        except Exception as exc:
                            errors.append(f"Freelancer · proyek terbaru: {type(exc).__name__} — {exc}")
                    continue
                try:
                    collected.extend(fetchers[source]())
                except Exception as exc:
                    errors.append(f"{source}: {type(exc).__name__} — {exc}")
        if collected:
            results = pd.DataFrame(collected).drop_duplicates(subset=["Posisi", "Perusahaan", "Link"])
            results["Skor kecocokan"] = results.apply(lambda item: fit_score(item, profile["keywords"]), axis=1)
            results["Prioritas"] = results["Skor kecocokan"].apply(
                lambda score: "Tinggi" if score >= 35 else ("Perlu ditinjau" if score >= 15 else "Rendah"))
            st.session_state.job_results = results.sort_values(
                ["Skor kecocokan", "Tanggal"], ascending=[False, False]).reset_index(drop=True)
        else:
            st.session_state.job_results = pd.DataFrame()
        st.session_state.search_errors = errors

    for error in st.session_state.get("search_errors", []):
        st.warning(error)

    results = st.session_state.job_results
    if not results.empty:
        high = int((results["Prioritas"] == "Tinggi").sum())
        m1, m2, m3 = st.columns(3)
        m1.metric("Lowongan ditemukan", len(results))
        m2.metric("Prioritas tinggi", high)
        m3.metric("Sumber aktif", results["Sumber"].nunique())
        st.info("Skor adalah penyaringan kata kunci awal, bukan penilaian HRD atau jaminan lolos seleksi. Baca persyaratan asli sebelum melamar.")
        f1, f2 = st.columns([2, 1])
        phrase = f1.text_input("Filter posisi/perusahaan/tags", key="result_filter")
        priority = f2.multiselect("Prioritas", ["Tinggi", "Perlu ditinjau", "Rendah"],
                                  default=["Tinggi", "Perlu ditinjau"])
        filtered = results[results["Prioritas"].isin(priority)].copy()
        if phrase:
            mask = filtered[["Posisi", "Perusahaan", "Tags", "Lokasi"]].astype(str).apply(
                lambda column: column.str.contains(phrase, case=False, na=False)).any(axis=1)
            filtered = filtered[mask]
        st.caption(f"{len(filtered)} lowongan setelah filter")
        display = filtered.copy()
        display.insert(0, "Pilih", False)
        edited = st.data_editor(
            display, hide_index=True, use_container_width=True,
            disabled=[column for column in display.columns if column != "Pilih"],
            column_config={
                "Pilih": st.column_config.CheckboxColumn("Tambah ke tracker"),
                "Link": st.column_config.LinkColumn("Buka lowongan", display_text="Buka"),
                "Skor kecocokan": st.column_config.ProgressColumn("Skor kecocokan", min_value=0, max_value=100),
            },
            key="job_results_editor",
        )
        if st.button("➕ Tambahkan pilihan ke tracker", type="primary"):
            selected = edited[edited["Pilih"]]
            tracker = st.session_state.application_tracker.copy()
            added = 0
            for _, item in selected.iterrows():
                duplicate = ((tracker["Posisi"] == item["Posisi"]) &
                             (tracker["Perusahaan"] == item["Perusahaan"])).any() if not tracker.empty else False
                if not duplicate:
                    tracker.loc[len(tracker)] = {
                        "Posisi": item["Posisi"], "Perusahaan": item["Perusahaan"],
                        "Lokasi": item["Lokasi"], "Sumber": item["Sumber"],
                        "Status": "Target", "Tanggal Lamar": "", "Kontak/HR": "",
                        "Tindak Lanjut": "", "Tanggal Tindak Lanjut": "", "Prioritas": item.get("Prioritas Aplikasi", "Belum ditetapkan"),
                        "Catatan": "", "Link": item["Link"],
                    }
                    added += 1
            st.session_state.application_tracker = tracker
            st.success(f"{added} lowongan baru ditambahkan ke tracker.")
    else:
        st.info("Pilih jalur karier, sesuaikan kata kunci, lalu klik **Cari lowongan**. Untuk lowongan Indonesia, aktifkan Jooble dengan API key.")



with tab_freelance:
    st.subheader("🌍 Freelancer — proyek dalam & luar negeri")
    st.write("Menu khusus proyek freelance, terpisah dari lowongan karyawan tetap. Periksa ruang lingkup, budget, milestone, reputasi klien, dan metode pembayaran sebelum mengajukan proposal.")
    with st.form("freelance_search_form"):
        freelance_keyword=st.text_input("Skill / kata kunci proyek",value="project management")
        freelance_market=st.selectbox("Target pasar",["Dalam negeri — Indonesia","Luar negeri — internasional","Remote — semua negara"])
        freelance_location=st.text_input("Lokasi klien / negara",value="Indonesia" if freelance_market.startswith("Dalam") else ("United States" if freelance_market.startswith("Luar") else "Remote"))
        freelance_category=st.selectbox("Kategori jasa",["Semua kategori","Project Management","Engineering & Construction","Data & Research","Finance & Accounting","Writing & Translation","Design & Creative","IT & Software","Admin & Virtual Assistance"])
        freelance_submit=st.form_submit_button("🔎 Cari proyek freelance",type="primary",use_container_width=True)
    portals={
      "Freelancer":"https://www.freelancer.com/search/projects/?keyword="+quote_plus(freelance_keyword),
      "Upwork":"https://www.upwork.com/nx/search/jobs/?q="+quote_plus(freelance_keyword),
      "Fiverr":"https://www.fiverr.com/search/gigs?query="+quote_plus(freelance_keyword),
      "PeoplePerHour":"https://www.peopleperhour.com/freelance-jobs?search="+quote_plus(freelance_keyword),
      "Guru":"https://www.guru.com/d/jobs/?search="+quote_plus(freelance_keyword),
      "Projects.co.id":"https://projects.co.id/public/browse_projects/listing?search="+quote_plus(freelance_keyword),
      "Sribu":"https://www.sribu.com/id/projects",
      "Fastwork":"https://fastwork.id/"}
    st.markdown("**Marketplace freelance**")
    portal_cols=st.columns(4)
    for i,(name,url) in enumerate(portals.items()):
        portal_cols[i%4].link_button(name,url,use_container_width=True)
    if freelance_submit:
        found=[]; errors=[]
        with st.spinner("Mencari proyek dari sumber API yang tersedia..."):
            if jooble_key:
                try:
                    found.extend(fetch_jooble(freelance_keyword,freelance_location,jooble_key))
                except Exception as exc:
                    errors.append("Jooble: {} — {}".format(type(exc).__name__,exc))
            else:
                errors.append("Jooble dilewati: JOOBLE_API_KEY belum diatur.")
            try:
                found.extend(fetch_freelancer(freelance_keyword,fl_token))
            except Exception as exc:
                errors.append("Freelancer API: {} — {}".format(type(exc).__name__,exc))
        if found:
            df=pd.DataFrame(found).drop_duplicates(subset=["Posisi","Perusahaan","Link"])
            loc=df["Lokasi"].astype(str).str.lower()
            source=df["Sumber"].astype(str).str.lower()
            indonesia_pattern="indonesia|jakarta|bandung|surabaya|yogyakarta|medan|semarang|makassar|bali"
            if freelance_market.startswith("Dalam"):
                # Only keep listings whose source explicitly labels an Indonesian location.
                # Freelancer API projects are global/remote and do not reliably expose client country.
                df=df[source.eq("jooble") & loc.str.contains(indonesia_pattern,regex=True,na=False)]
            elif freelance_market.startswith("Luar"):
                # Freelancer marketplace projects are global; exclude only clearly Indonesian Jooble listings.
                is_freelancer=source.eq("freelancer")
                is_non_indonesian_jooble=source.eq("jooble") & ~loc.str.contains(indonesia_pattern,regex=True,na=False) & ~loc.str.fullmatch("remote|worldwide|anywhere",na=False)
                df=df[is_freelancer | is_non_indonesian_jooble]
            if freelance_category!="Semua kategori":
                terms=[x for x in freelance_category.lower().replace("&"," ").split() if len(x)>2]
                mask=df[["Posisi","Tags"]].astype(str).apply(lambda col: col.str.lower().apply(lambda val:any(t in val for t in terms))).any(axis=1)
                df=df[mask]
            st.session_state.freelance_results=df.reset_index(drop=True)
        else:
            st.session_state.freelance_results=pd.DataFrame()
        st.session_state.freelance_errors=errors
        st.session_state.freelance_market_label=freelance_market
    for err in st.session_state.get("freelance_errors",[]):
        st.warning(err)
    fr=st.session_state.get("freelance_results",pd.DataFrame())
    if not fr.empty:
        st.success("{} listing ditemukan untuk {}.".format(len(fr),st.session_state.get("freelance_market_label","target pasar")))
        view=fr.copy(); view.insert(0,"Pilih",False)
        chosen=st.data_editor(view,hide_index=True,use_container_width=True,
          disabled=[x for x in view.columns if x!="Pilih"],
          column_config={"Pilih":st.column_config.CheckboxColumn("Tambah ke tracker"),
                         "Link":st.column_config.LinkColumn("Detail / Apply",display_text="Buka proyek")},
          key="freelance_results_editor")
        if st.button("➕ Tambahkan proyek terpilih ke tracker",key="freelance_add_tracker"):
            tracker=st.session_state.application_tracker.copy(); added=0
            for _,item in chosen[chosen["Pilih"]].iterrows():
                duplicate=((tracker["Posisi"]==item["Posisi"])&(tracker["Perusahaan"]==item["Perusahaan"])).any() if not tracker.empty else False
                if not duplicate:
                    tracker.loc[len(tracker)]={"Posisi":item["Posisi"],"Perusahaan":item["Perusahaan"],"Lokasi":item["Lokasi"],
                      "Sumber":item["Sumber"],"Status":"Target","Tanggal Lamar":"","Kontak/HR":"",
                      "Tindak Lanjut":"Proyek freelance — periksa scope, milestone, budget, dan terms.",
                      "Tanggal Tindak Lanjut":"","Prioritas":"Belum ditetapkan","Catatan":"Dari menu Freelancer.","Link":item["Link"]}
                    added+=1
            st.session_state.application_tracker=tracker
            st.success("{} proyek ditambahkan ke tracker.".format(added))
        st.download_button("⬇️ Unduh hasil CSV",fr.to_csv(index=False).encode("utf-8-sig"),"freelance_projects.csv","text/csv")
    elif freelance_submit:
        st.info("Belum ada hasil API untuk filter ini. Gunakan marketplace di atas untuk menelusuri listing langsung.")
    st.caption("Filter lokasi bergantung pada label lokasi dari API; listing Remote/Global tidak selalu menunjukkan negara klien. Periksa syarat platform, biaya, escrow, dan risiko penipuan sebelum menerima proyek.")

with tab_cv:
    st.subheader("AI CV Analyzer")
    st.caption("Unggah CV, periksa hasil ekstraksi, lalu evaluasi relevansi dan kualitasnya.")
    cv_file = st.file_uploader("Unggah CV (PDF, DOCX, TXT)", type=["pdf", "docx", "txt"], key="cv_upload")
    if cv_file is not None:
        try:
            extracted = extract_cv_text(cv_file)
            if extracted.strip():
                st.session_state.cv_text = extracted[:30000]
                st.success(f"CV terbaca: {len(extracted):,} karakter.")
            else:
                st.warning("Teks tidak ditemukan. PDF hasil scan memerlukan OCR terlebih dahulu.")
        except Exception as exc:
            st.error(f"Gagal membaca CV: {exc}")
    cv_text = st.text_area("Teks CV (dapat diedit)", value=st.session_state.cv_text, height=230, key="cv_text_input")
    st.session_state.cv_text = cv_text
    cv_track = st.selectbox("Target evaluasi", list(ROLE_PROFILES), key="cv_target")
    if st.button("Analisis struktur dan kata kunci CV", type="primary", key="cv_analyze"):
        if not cv_text.strip():
            st.warning("Unggah CV atau tempel teks terlebih dahulu.")
        else:
            sections = {
                "Kontak": bool(re.search(r"@|\+?\d[\d\s-]{7,}", cv_text)),
                "Ringkasan profesional": any(x in cv_text.lower() for x in ["professional summary", "profil", "summary", "objective"]),
                "Pengalaman kerja": any(x in cv_text.lower() for x in ["experience", "pengalaman", "employment"]),
                "Pendidikan": any(x in cv_text.lower() for x in ["education", "pendidikan", "university", "universitas"]),
                "Keterampilan": any(x in cv_text.lower() for x in ["skills", "keahlian", "competencies", "kompetensi"]),
                "Pencapaian terukur": bool(re.search(r"\b\d+\s?%|\b\d+[,.]?\d*\s?(million|billion|juta|miliar|ton|km|proyek)", cv_text.lower())),
            }
            matched = keyword_match(cv_text, ROLE_PROFILES[cv_track]["keywords"])
            st.session_state.cv_analysis = {"sections": sections, "matched": matched, "track": cv_track}
    analysis_result = st.session_state.get("cv_analysis")
    if analysis_result:
        st.metric("Kata kunci relevan", f"{len(analysis_result['matched'])} / {len(ROLE_PROFILES[analysis_result['track']]['keywords'])}")
        for section, present in analysis_result["sections"].items():
            st.write(("✅ " if present else "⚠️ ") + section)
        st.write("**Kata kunci terdeteksi:** " + (", ".join(analysis_result["matched"]) or "Belum ditemukan"))
    if st.button("Minta evaluasi AI mendalam", key="cv_ai_review_button"):
        if not cv_text.strip():
            st.warning("Isi CV terlebih dahulu.")
        else:
            try:
                st.session_state.cv_ai_review = call_ai(
                    "Anda konsultan rekrutmen senior. Evaluasi CV secara spesifik dan konstruktif: positioning, kekuatan, kelemahan, keyword gap, dan lima perbaikan prioritas. Jangan mengarang fakta atau pencapaian.",
                    f"Target: {cv_track}. Konteks kandidat: sekitar 7 tahun mining termasuk kepala produksi dan sekitar 7 tahun konstruksi/sipil.\nCV:\n{cv_text[:25000]}",
                    secret("GROQ_API_KEY"))
            except Exception as exc:
                st.error(f"Evaluasi AI belum tersedia: {exc}")
    if st.session_state.get("cv_ai_review"):
        st.markdown(st.session_state.cv_ai_review)
    st.info("Pemeriksaan lokal bersifat heuristik, bukan skor ATS perusahaan atau jaminan lolos seleksi.")


with tab_cv_jobs:
    st.subheader("CV Job Finder — rekomendasi lowongan berbasis CV")
    st.caption("Engine menggabungkan bukti keterampilan dari CV, jalur karier pilihan Anda, dan kecocokan jabatan/lokasi. Skor bersifat heuristik dan dapat dijelaskan.")
    finder_cv = st.session_state.cv_text
    if not finder_cv.strip():
        st.warning("Mulai dengan mengunggah CV di tab AI CV Analyzer. Setelah CV terbaca, kembali ke menu ini.")
    else:
        preferred_track = st.selectbox(
            "Preferensi karier Anda",
            list(ROLE_PROFILES),
            index=list(ROLE_PROFILES).index("Investment & Finance (career transition)"),
            key="finder_preferred_track",
        )
        finder_location = st.text_input("Lokasi pekerjaan yang diinginkan", value=location, key="finder_location")
        finder_sources = st.multiselect(
            "Sumber lowongan yang dicari",
            ["Jooble", "Remotive", "RemoteOK", "Arbeitnow", "Freelancer"],
            default=["Jooble", "Remotive", "RemoteOK", "Freelancer"],
            key="finder_sources",
        )
        st.markdown("**Bobot preferensi karier Anda**")
        st.caption("Atur prioritas pribadi. Bobot 5 berarti sangat diprioritaskan; 1 berarti prioritas rendah. Engine tetap memeriksa bukti keterampilan pada CV.")
        w1, w2, w3 = st.columns(3)
        mining_weight = w1.slider("Mining / Operasional", 1, 5, 4, key="pref_mining")
        construction_weight = w2.slider("Konstruksi / Sipil", 1, 5, 3, key="pref_construction")
        finance_weight = w3.slider("Finance / Investment", 1, 5, 5, key="pref_finance")
        preference_weights = {
            "Mining & Operations Leadership": mining_weight,
            "Construction & Civil Project Management": construction_weight,
            "Investment & Finance (career transition)": finance_weight,
        }
        candidate_context = {
            "declared_experience_years": 14,
            "experience_by_track": {"Mining & Operations": 7, "Construction & Civil": 7},
            "background_tracks": [
                "Mining & Operations Leadership",
                "Construction & Civil Project Management",
            ],
            "career_goal": "Membangun karier sebagai investment professional; terbuka pada peran finance yang memanfaatkan pengalaman mining dan konstruksi.",
        }
        candidate_profile = extract_candidate_profile(
            finder_cv, preferred_track, preference_weights, candidate_context
        )

        # Automatically search once whenever the CV or search preferences change.
        import hashlib
        search_fingerprint = hashlib.sha256(
            (finder_cv + repr((preferred_track, finder_location, finder_sources,
                               preference_weights, bool(jooble_key), bool(fl_token)))).encode("utf-8")
        ).hexdigest()
        if st.session_state.get("cv_finder_fingerprint") != search_fingerprint:
            with st.spinner("CV terbaca. Menemukan dan menyaring lowongan yang sesuai profil Anda..."):
                auto_results, auto_errors, auto_queries = run_cv_job_search(
                    candidate_profile, preferred_track, finder_location,
                    preference_weights, finder_sources, jooble_key, fl_token
                )
            st.session_state.cv_finder_results = auto_results
            st.session_state.cv_finder_errors = auto_errors
            st.session_state.cv_finder_queries = auto_queries
            st.session_state.cv_finder_fingerprint = search_fingerprint
            st.session_state.cv_finder_last_search = "Otomatis setelah profil CV / preferensi berubah"
        st.markdown("**Profil kandidat yang terdeteksi**")
        p1, p2, p3 = st.columns(3)
        p1.metric("Skill/kompetensi terdeteksi", len(candidate_profile["skills"]))
        p2.metric("Estimasi senioritas", f"{candidate_profile['years_detected']} tahun" if candidate_profile["years_detected"] else "Belum terbaca")
        p3.metric("Status transisi finance", candidate_profile["finance_readiness"])
        st.caption("Dasar estimasi senioritas: " + candidate_profile["years_source"] + ". Konteks profil dipisahkan dari bukti keterampilan yang benar-benar terbaca di CV.")
        st.write("**Jalur yang didukung bukti CV:** " + (" · ".join(candidate_profile["inferred_tracks"]) if candidate_profile["inferred_tracks"] else "Belum cukup bukti spesifik; gunakan bobot preferensi dan latar belakang yang Anda nyatakan."))
        st.write("**Latar belakang yang Anda nyatakan:** sekitar 7 tahun mining/operasional dan 7 tahun konstruksi/sipil (sekitar 14 tahun gabungan). Angka ini konteks pengalaman, bukan bukti otomatis atas setiap skill.")
        st.info(candidate_profile["transition_note"])
        if candidate_profile["transferable_skills"]:
            st.write("**Kompetensi lintas industri yang dapat dijembatani ke finance:** " + ", ".join(candidate_profile["transferable_skills"].values()))
        st.write("**Prioritas pilihan Anda:** " + " · ".join(f"{name} ({weight}/5)" for name, weight in sorted(preference_weights.items(), key=lambda item: item[1], reverse=True)))
        st.write("**Jalur yang dianalisis:** " + " · ".join(candidate_profile["tracks"]))
        if candidate_profile["skills"]:
            st.write("**Kompetensi dari CV:** " + ", ".join(x.replace("_", " ").title() for x in candidate_profile["skills"]))
            evidence_rows = [
                {"Kompetensi": skill.replace("_", " ").title(), "Istilah yang ditemukan": ", ".join(terms),
                 "Kekuatan sinyal": candidate_profile.get("evidence_strength", {}).get(skill, "single signal")}
                for skill, terms in candidate_profile.get("evidence", {}).items()
            ]
            with st.expander("Lihat jejak bukti kompetensi dari CV"):
                st.dataframe(pd.DataFrame(evidence_rows), hide_index=True, use_container_width=True)
        ranked_roles = rank_candidate_roles(candidate_profile, preferred_track, preference_weights, top_n=24)
        candidate_profile["recommended_roles"] = [item["role"] for item in ranked_roles]
        st.write("**Jabatan target yang disarankan (peringkat engine):**")
        role_table = pd.DataFrame([{
            "Jabatan": item["role"], "Jalur": item["track"],
            "Skor prioritas": item["score"], "Bukti CV": ", ".join(item["matched_skills"]) or "Belum terbaca",
            "Skill belum terverifikasi": ", ".join(item["unverified_skills"]) or "-"
        } for item in ranked_roles[:12]])
        st.dataframe(role_table, hide_index=True, use_container_width=True)
        st.caption("Peringkat jabatan menggabungkan bukti CV, prioritas jalur pilihan, dan nilai transferabilitas untuk peran jembatan. Skor bukan peluang diterima.")
        action_plan = build_candidate_action_plan(candidate_profile, preferred_track, preference_weights)
        career_strategy = action_plan["strategy"]
        st.markdown("**Peta transisi dan pengembangan karier**")
        st.write("**Status jalur:** " + career_strategy["readiness"])
        st.write(career_strategy["rationale"])
        for stage in career_strategy["pathway"]:
            with st.expander(f'{stage["stage"]} — {", ".join(stage["roles"])}'):
                st.write(stage["purpose"])
        st.write("**Fokus pengembangan:**")
        for item in career_strategy["development_priorities"]:
            st.write("• " + item)
        if career_strategy["skill_gaps"]:
            st.caption("Area yang belum terdeteksi dari CV (bukan berarti tidak dimiliki): " + ", ".join(career_strategy["skill_gaps"]))
        st.caption(career_strategy["guardrail"])
        st.markdown("**Rencana aksi pengembangan kompetensi**")
        st.dataframe(pd.DataFrame(action_plan["actions"]), hide_index=True, use_container_width=True)
        st.caption("Rekomendasi menggabungkan preferensi Anda dengan bukti CV. Jalur finance tetap ditampilkan sebagai jalur transisi bila kompetensinya muncul di CV atau dipilih.")

        # v6: CV positioning variants are evidence-aware and use fill-in templates.
        positioning = build_career_positioning(candidate_profile, preferred_track, preference_weights)
        st.markdown("**Career Positioning & CV Optimization — 3 versi profil karier**")
        st.caption("Pilih narasi sesuai lowongan. Engine tidak mengarang angka, pencapaian, sertifikasi, nilai proyek, atau pengalaman investasi.")
        for track_name, variant in positioning["variants"].items():
            with st.expander(variant["headline"]):
                st.write(variant["summary"])
                st.write("**Target jabatan:** " + " · ".join(variant["target_roles"]))
                st.write("**Sinyal kompetensi dari CV:** " + (", ".join(x.replace("_", " ").title() for x in variant["detected_skills"]) or "Belum terdeteksi; perlu klarifikasi"))
                st.write("**Bukti yang perlu disiapkan:**")
                for proof in variant["proof_focus"]:
                    st.write("• " + proof)
                st.caption(variant["guardrail"])
        with st.expander("Template achievement bullets — lengkapi hanya dengan data aktual"):
            st.dataframe(pd.DataFrame({"Template": positioning["achievement_bullet_templates"]}), hide_index=True, use_container_width=True)
            st.info(positioning["evidence_policy"])
        with st.expander("Roadmap pengembangan 6–12 bulan untuk finance & investment"):
            st.caption("Roadmap ini mengikuti prioritas transisi finance; hasilnya berupa artefak portofolio, bukan klaim pengalaman kerja.")
            st.dataframe(pd.DataFrame(positioning["finance_roadmap"], columns=["Periode", "Fokus", "Bukti hasil"]), hide_index=True, use_container_width=True)

        with st.expander("Recruiter Intelligence — prioritas perusahaan berdasarkan lowongan yang ditemukan"):
            st.caption("Hanya perusahaan yang benar-benar muncul pada hasil pencarian. Skor mengukur relevansi sektor, preferensi jalur, dan kelengkapan informasi lowongan; bukan reputasi perusahaan atau peluang diterima.")
            employer_targets = rank_employer_targets(
                st.session_state.get("cv_finder_results", pd.DataFrame()).to_dict("records"),
                candidate_profile, preferred_track, preference_weights, top_n=20
            ) if not st.session_state.get("cv_finder_results", pd.DataFrame()).empty else []
            if employer_targets:
                st.dataframe(pd.DataFrame(employer_targets), hide_index=True, use_container_width=True)
            else:
                st.info("Daftar prioritas perusahaan akan muncul setelah pencarian lowongan menghasilkan nama perusahaan.")
        with st.expander("Application Brief Builder — persiapan lamaran per posisi"):
            brief_source = st.session_state.get("cv_finder_results", pd.DataFrame())
            if not brief_source.empty:
                brief_labels = [
                    f"{row.get('Posisi', 'Posisi')} | {row.get('Perusahaan', 'Perusahaan')}"
                    for _, row in brief_source.iterrows()
                ]
                selected_brief_label = st.selectbox("Pilih lowongan untuk menyiapkan brief", brief_labels, key="application_brief_job")
                selected_brief_index = brief_labels.index(selected_brief_label)
                selected_brief_job = brief_source.iloc[selected_brief_index].to_dict()
                application_brief = build_application_brief(
                    selected_brief_job, candidate_profile,
                    selected_brief_job.get("Skor Prioritas Final"), preferred_track
                )
                st.metric("Skor kesiapan aplikasi", f"{application_brief['application_readiness_score']}/100", help="Skor heuristik gabungan kecocokan, bukti persyaratan, dan kualitas listing; bukan peluang diterima.")
                st.write("**Prioritas aplikasi:** " + application_brief["application_priority"])
                st.caption(application_brief["readiness_note"])
                st.write("**Ringkasan CV awal**")
                st.write(application_brief["cv_summary_draft"])
                st.write("**Kata kunci yang didukung CV:** " + (", ".join(application_brief["keywords_supported_by_cv"]) or "Belum terdeteksi"))
                st.write("**Konsep pekerjaan yang perlu dijawab:** " + (", ".join(application_brief["concepts_to_address"]) or "Tidak ada gap konsep yang terdeteksi"))
                st.write("**Persyaratan wajib yang perlu klarifikasi:** " + (", ".join(application_brief["required_evidence_to_clarify"]) or "Tidak ada sinyal persyaratan wajib yang belum terverifikasi"))
                st.markdown("**Checklist sebelum mengirim lamaran**")
                for checklist_item in application_brief["application_checklist"]:
                    st.write("• " + checklist_item)
                st.caption(application_brief["guardrail"])

                transition = assess_career_transition_feasibility(
                    selected_brief_job, candidate_profile,
                    selected_brief_job.get("Skor Prioritas Final", selected_brief_job.get("Skor Gabungan", 0)),
                    preferred_track, preference_weights
                )
                st.markdown("**Career Transition Feasibility**")
                st.write(f"**Klasifikasi:** {transition['transition_label']} · **Kesiapan:** {transition['transition_readiness_score']}/100")
                st.caption(transition["seniority_context"] + " " + transition["interpretation"])
                st.write(transition["recommended_action"])
                if transition["mandatory_evidence_to_verify"]:
                    st.warning("Syarat wajib untuk diverifikasi: " + ", ".join(transition["mandatory_evidence_to_verify"]))

                outreach = build_recruiter_outreach(selected_brief_job, candidate_profile)
                st.markdown("**Recruiter Outreach Draft**")
                st.caption("Template dapat disalin dan disesuaikan; sistem tidak mengarang identitas atau kontak recruiter.")
                st.text_area("Pesan pendek untuk recruiter", value=outreach["message"], height=150, key="jobhub_outreach_message")
                st.caption("Sebelum dikirim: " + " ".join(outreach["personalization_prompts"]))

                learning_plan = build_skill_development_plan(
                    brief_source.to_dict("records"), candidate_profile, preferred_track, 90
                )
                st.markdown("**Career Development Feedback Loop — 30/60/90 hari**")
                if learning_plan["priority_gaps"]:
                    st.dataframe(pd.DataFrame(learning_plan["priority_gaps"]), hide_index=True, use_container_width=True)
                st.dataframe(pd.DataFrame(learning_plan["milestones"]), hide_index=True, use_container_width=True)
                st.caption(learning_plan["principle"])

                interview_pack = build_interview_competency_pack(selected_brief_job, candidate_profile)
                st.markdown("**Interview Intelligence — pertanyaan berbasis posisi**")
                for question_index, item in enumerate(interview_pack["questions"], start=1):
                    st.markdown(f"**{question_index}. {item['area']}: {item['question']}**")
                    st.write("**Bukti jawaban yang perlu disiapkan:** " + item["evidence"])
                st.write("**Kerangka STAR**")
                for step in interview_pack["answer_framework"]:
                    st.write("• " + step)
                st.caption(interview_pack["guardrail"])
            else:
                st.info("Application brief tersedia setelah lowongan ditemukan.")

        preferred_role_for_links = st.selectbox("Jabatan untuk pencarian di job board", candidate_profile["recommended_roles"], key="finder_manual_role")
        manual_links = search_links(preferred_role_for_links, finder_location)
        manual_cols = st.columns(3)
        for link_index, (board_name, board_url) in enumerate(manual_links.items()):
            manual_cols[link_index % 3].link_button(board_name, board_url, use_container_width=True)
        if st.button("🔄 Cari ulang lowongan berdasarkan CV", type="primary", key="cv_finder_search"):
            with st.spinner("Memperbarui pencarian dari variasi jabatan yang direkomendasikan..."):
                refreshed_results, refreshed_errors, refreshed_queries = run_cv_job_search(
                    candidate_profile, preferred_track, finder_location,
                    preference_weights, finder_sources, jooble_key, fl_token
                )
            st.session_state.cv_finder_results = refreshed_results
            st.session_state.cv_finder_errors = refreshed_errors
            st.session_state.cv_finder_queries = refreshed_queries
            st.session_state.cv_finder_fingerprint = search_fingerprint
            st.session_state.cv_finder_last_search = "Pencarian manual terbaru"

        for error in st.session_state.get("cv_finder_errors", [])[:8]:
            st.warning(error)
        finder_results = st.session_state.get("cv_finder_results", pd.DataFrame())
        if not finder_results.empty:
            a, b, c, d = st.columns(4)
            a.metric("Lowongan unik", len(finder_results))
            b.metric("Prioritas tinggi", int((finder_results["Rekomendasi"] == "Prioritas tinggi").sum()))
            c.metric("Sumber terjangkau", finder_results["Sumber"].nunique())
            d.metric("Data cukup kuat", int((finder_results["Kepercayaan Data (%)"] >= 65).sum()))
            st.info("Engine menggabungkan bukti CV (35%), prioritas pribadi Anda (25%), kecocokan jabatan (20%), senioritas (10%), dan lokasi (10%). Skor Prioritas Final juga memperhitungkan kebaruan listing; Kepercayaan Data menilai kelengkapan informasi lowongan. Skor bukan probabilitas diterima. Skill yang belum terbukti di CV bukan berarti Anda tidak memilikinya.")
            st.caption("Lapisan requirement intelligence memisahkan sinyal persyaratan dan preferensi, bukti CV yang cocok, serta syarat yang belum terverifikasi. Semantic matching membaca konsep pekerjaan; application strategy mengubah hasilnya menjadi langkah apply yang realistis. Tidak ada auto-rejection.")
            view = finder_results.copy()
            view.insert(0, "Pilih", False)
            chosen = st.data_editor(
                view, hide_index=True, use_container_width=True,
                disabled=[col for col in view.columns if col != "Pilih"],
                column_config={
                    "Pilih": st.column_config.CheckboxColumn("Pilih"),
                    "Link": st.column_config.LinkColumn("Halaman Apply", display_text="Buka / Apply"),
                    "Skor Prioritas Final": st.column_config.ProgressColumn("Skor Prioritas Final", min_value=0, max_value=100),
                    "Skor Relevansi": st.column_config.ProgressColumn("Skor Relevansi", min_value=0, max_value=100),
                    "Kepercayaan Data (%)": st.column_config.ProgressColumn("Kepercayaan Data", min_value=0, max_value=100),
                },
                key="cv_finder_editor",
            )
            if st.button("➕ Tambahkan lowongan terpilih ke tracker", key="cv_finder_add_tracker"):
                tracker = st.session_state.application_tracker.copy()
                added = 0
                for _, item in chosen[chosen["Pilih"]].iterrows():
                    duplicate = ((tracker["Posisi"] == item["Posisi"]) & (tracker["Perusahaan"] == item["Perusahaan"])).any() if not tracker.empty else False
                    if not duplicate:
                        tracker.loc[len(tracker)] = {
                            "Posisi": item["Posisi"], "Perusahaan": item["Perusahaan"],
                            "Lokasi": item["Lokasi"], "Sumber": item["Sumber"],
                            "Status": "Target", "Tanggal Lamar": "", "Kontak/HR": "",
                            "Tindak Lanjut": "Direkomendasikan oleh CV Job Finder; periksa halaman lowongan sebelum apply.",
                            "Link": item["Link"],
                        }
                        added += 1
                st.session_state.application_tracker = tracker
                st.success(f"{added} lowongan ditambahkan ke tracker.")
            with st.expander("Lihat strategi melamar dan penjelasan semantic matching"):
                strategy_cols = [c for c in ["Posisi", "Perusahaan", "Strategi Melamar", "Tindakan Berikutnya", "Rencana Aksi", "Konsep Relevan", "Gap Konsep", "Cakupan Semantik (%)", "Peran Jembatan Finance", "Bukti Transferable"] if c in finder_results.columns]
                st.dataframe(finder_results[strategy_cols], hide_index=True, use_container_width=True)
            st.download_button(
                "⬇️ Unduh hasil rekomendasi CSV",
                data=finder_results.to_csv(index=False).encode("utf-8-sig"),
                file_name="cv_job_recommendations.csv", mime="text/csv",
            )
        else:
            st.info("Belum ada hasil. Periksa API key Jooble dan sumber pencarian. Remote job APIs dapat memiliki cakupan geografis yang terbatas.")
        st.warning("Pengiriman lamaran otomatis lintas LinkedIn/JobStreet/Indeed belum diaktifkan: masing-masing platform memerlukan integrasi resmi dan izin tersendiri. Tombol Buka / Apply membawa Anda ke halaman sumber; pengguna tetap mengonfirmasi pengiriman.")

with tab_match:
    st.subheader("AI Job Matching")
    st.caption("Bandingkan CV dengan persyaratan lowongan dan identifikasi gap yang perlu ditangani.")
    jd = st.text_area("Job description / requirements", height=220, key="match_jd")
    match_cv = st.text_area("CV / ringkasan pengalaman", value=st.session_state.cv_text, height=170, key="match_cv_text")
    if st.button("Jalankan AI Job Matching", type="primary", key="match_run"):
        if not jd.strip() or not match_cv.strip():
            st.warning("Isi job description dan CV terlebih dahulu.")
        else:
            try:
                st.session_state.match_ai_result = call_ai(
                    "Anda analis talent acquisition. Bandingkan CV dan lowongan. Pisahkan syarat wajib/preferensi, bukti pengalaman yang relevan, gap nyata, pertanyaan klarifikasi, serta rekomendasi APPLY / CONSIDER / LOW PRIORITY. Jangan menyamakan kata kunci dengan kompetensi dan jangan mengarang pengalaman.",
                    f"JOB DESCRIPTION:\n{jd[:16000]}\n\nCV:\n{match_cv[:16000]}",
                    secret("GROQ_API_KEY"))
            except Exception as exc:
                st.error(f"AI matching belum tersedia: {exc}")
    if st.session_state.get("match_ai_result"):
        st.markdown(st.session_state.match_ai_result)

with tab_letter:
    st.subheader("AI Cover Letter Generator")
    with st.form("cover_letter_form"):
        role = st.text_input("Posisi", placeholder="Production Manager")
        company = st.text_input("Perusahaan")
        language = st.selectbox("Bahasa", ["Bahasa Indonesia", "English"])
        tone = st.selectbox("Gaya", ["Profesional dan ringkas", "Senior dan berorientasi hasil", "Formal"])
        letter_cv = st.text_area("CV / pencapaian relevan", value=st.session_state.cv_text, height=150)
        letter_jd = st.text_area("Deskripsi lowongan", height=130)
        letter_submit = st.form_submit_button("Buat cover letter", type="primary")
    if letter_submit:
        if not role.strip() or not company.strip() or not letter_cv.strip():
            st.warning("Posisi, perusahaan, dan CV wajib diisi.")
        else:
            try:
                st.session_state.generated_letter = call_ai(
                    "Tulis surat lamaran yang spesifik, ringkas, faktual, dan siap diedit. Jangan mengarang angka, sertifikasi, pencapaian, atau kontak. Gunakan placeholder bila data tidak tersedia.",
                    f"Bahasa: {language}. Gaya: {tone}. Posisi: {role}. Perusahaan: {company}.\nCV:\n{letter_cv[:14000]}\nLowongan:\n{letter_jd[:10000]}\nMaksimal 300 kata.",
                    secret("GROQ_API_KEY"))
            except Exception as exc:
                st.error(f"Cover letter belum tersedia: {exc}")
    if st.session_state.get("generated_letter"):
        st.text_area("Draf cover letter", value=st.session_state.generated_letter, height=300)
        st.download_button("Unduh draf TXT", st.session_state.generated_letter.encode("utf-8"), "cover_letter.txt", "text/plain")

with tab_interview:
    st.subheader("Interview Preparation & Interview Forecast")
    st.caption("Unggah beberapa deskripsi lowongan sekaligus. Setiap file akan menjadi lowongan terpisah yang dapat dianalisis satu per satu, atau pilih lowongan dari hasil pencarian.")
    uploaded_job_files = st.file_uploader(
        "Unggah deskripsi lowongan pekerjaan (PDF, DOCX, TXT)",
        type=["pdf", "docx", "txt"], accept_multiple_files=True,
        key="interview_job_uploads"
    )
    interview_options = {}
    for source_label, frame in [
        ("Pencarian", st.session_state.get("job_results", pd.DataFrame())),
        ("CV Job Finder", st.session_state.get("cv_finder_results", pd.DataFrame())),
    ]:
        if isinstance(frame, pd.DataFrame) and not frame.empty:
            for _, row in frame.iterrows():
                role_name = str(row.get("Posisi", "Posisi tidak diketahui"))
                company_name = str(row.get("Perusahaan", "Perusahaan tidak diketahui"))
                location_name = str(row.get("Lokasi", ""))
                label = f"{source_label} · {role_name} — {company_name} ({location_name})"
                interview_options[label] = {
                    "role": role_name, "company": company_name,
                    "location": location_name,
                    "description": str(row.get("Deskripsi", row.get("Description", row.get("Tags", "")))),
                    "link": str(row.get("Link", "")), "source": source_label,
                }
    uploaded_texts = {}
    if uploaded_job_files:
        for file_index, job_file in enumerate(uploaded_job_files):
            try:
                job_text = extract_cv_text(job_file).strip()
                if not job_text:
                    st.warning(f"{job_file.name}: teks tidak terbaca. Jika PDF hasil scan, lakukan OCR terlebih dahulu.")
                    continue
                upload_label = f"File upload · {job_file.name}" if job_file.name not in [x.get("filename") for x in interview_options.values()] else f"File upload · {job_file.name} (file {file_index + 1})"
                uploaded_texts[upload_label] = job_text[:15000]
                interview_options[upload_label] = {
                    "role": "", "company": "", "location": "",
                    "description": job_text[:15000], "link": "",
                    "source": "File upload", "filename": job_file.name,
                }
            except Exception as exc:
                st.error(f"Gagal membaca {job_file.name}: {exc}")
    if interview_options:
        selected_interview_label = st.selectbox(
            "Pilih satu lowongan yang ingin dianalisis",
            list(interview_options), key="interview_job_selection"
        )
        selected_interview_job = interview_options[selected_interview_label]
        st.caption(f"Sumber: {selected_interview_job['source']}")
        if selected_interview_job["link"].startswith("http"):
            st.link_button("Buka deskripsi lowongan asli", selected_interview_job["link"])
        prep_role = st.text_input(
            "Posisi / jabatan", value=selected_interview_job["role"],
            key="interview_role_" + str(list(interview_options).index(selected_interview_label))
        )
        prep_company = st.text_input(
            "Perusahaan", value=selected_interview_job["company"],
            key="interview_company_" + str(list(interview_options).index(selected_interview_label))
        )
        prep_jd_default = selected_interview_job["description"]
    else:
        st.info("Unggah satu atau beberapa deskripsi lowongan, atau cari lowongan melalui menu Pencarian / CV Job Finder.")
        selected_interview_job = {"location": "", "source": "Input manual"}
        prep_role = st.text_input("Posisi / jabatan", value="Production Manager / Mining Operations Manager")
        prep_company = st.text_input("Perusahaan", key="interview_company_manual")
        prep_jd_default = ""
    context_id = str(abs(hash((selected_interview_label if interview_options else "manual", prep_role, prep_company))))
    prep_jd = st.text_area(
        "Deskripsi / persyaratan lowongan", value=prep_jd_default[:10000],
        height=180, key="interview_jd_" + context_id
    )
    prep_lang = st.selectbox("Bahasa latihan", ["Bahasa Indonesia", "English"], key="interview_language")

    # Batch forecast: generate a separate interview estimate for every uploaded vacancy.
    if uploaded_texts:
        st.markdown("#### Analisis seluruh lowongan yang diunggah")
        st.caption(f"{len(uploaded_texts)} file lowongan siap dianalisis. Setiap file akan memperoleh hasil dan riwayatnya sendiri.")
        if st.button("🚀 Estimasikan interview untuk SEMUA file", type="primary", key="interview_batch_forecast_button"):
            st.session_state.interview_forecasts = st.session_state.get("interview_forecasts", {})
            batch_errors = []
            batch_progress = st.progress(0, text="Menyiapkan analisis...")
            for batch_index, (batch_label, batch_jd) in enumerate(uploaded_texts.items()):
                try:
                    batch_context_id = str(abs(hash((batch_label, batch_jd))))
                    batch_result = call_ai(
                        "Anda adalah recruitment analyst dan interview coach senior. Analisis HANYA lowongan yang diberikan. Buat perkiraan seleksi spesifik: (1) tahapan seleksi berurutan, (2) estimasi jumlah putaran dan tipe pewawancara, (3) rentang waktu screening hingga keputusan akhir, (4) fokus dan contoh pertanyaan tiap putaran, (5) kompetensi, bukti pengalaman, dan dokumen yang harus disiapkan, (6) faktor yang mempercepat/memperlambat, (7) rencana persiapan 7 hari. Identifikasi posisi dan perusahaan dari deskripsi jika tersedia. Jika informasi tidak ada, nyatakan asumsi dan tingkat keyakinan. Jangan mengklaim mengetahui jadwal atau kebijakan internal perusahaan. Pisahkan fakta lowongan dari estimasi umum.",
                        f"Bahasa: {prep_lang}. Nama file: {batch_label}. DESKRIPSI LOWONGAN:\n{batch_jd[:12000]}\nKonteks kandidat: sekitar 7 tahun pengalaman mining termasuk kepala produksi dan sekitar 7 tahun konstruksi/sipil. Jangan mengarang pencapaian kandidat.",
                        secret("GROQ_API_KEY")
                    )
                    st.session_state.interview_forecasts[batch_context_id] = {
                        "label": batch_label, "result": batch_result
                    }
                except Exception as exc:
                    batch_errors.append(f"{batch_label}: {exc}")
                batch_progress.progress((batch_index + 1) / len(uploaded_texts), text=f"Menganalisis {batch_index + 1}/{len(uploaded_texts)}: {batch_label}")
            st.session_state.interview_batch_errors = batch_errors
            st.success(f"Selesai. {len(uploaded_texts) - len(batch_errors)} dari {len(uploaded_texts)} lowongan berhasil dianalisis.")
            if batch_errors:
                for batch_error in batch_errors:
                    st.warning(batch_error)

    if st.button("📅 Estimasikan proses interview untuk lowongan ini", type="primary", key="interview_forecast_button"):
        if not prep_role.strip() and not prep_jd.strip():
            st.warning("Isi posisi atau unggah deskripsi lowongan terlebih dahulu.")
        else:
            try:
                result = call_ai(
                    "Anda adalah recruitment analyst dan interview coach senior. Analisis HANYA lowongan yang diberikan. Buat perkiraan seleksi spesifik: (1) tahapan seleksi berurutan, (2) estimasi jumlah putaran dan tipe pewawancara, (3) rentang waktu screening hingga keputusan akhir, (4) fokus dan contoh pertanyaan tiap putaran, (5) kompetensi, bukti pengalaman, dan dokumen yang harus disiapkan, (6) faktor yang mempercepat/memperlambat, (7) rencana persiapan 7 hari. Jika informasi tidak ada, nyatakan asumsi dan tingkat keyakinan. Jangan mengklaim mengetahui jadwal atau kebijakan internal perusahaan. Pisahkan fakta lowongan dari estimasi umum.",
                    f"Bahasa: {prep_lang}. Posisi: {prep_role}. Perusahaan: {prep_company}. Lokasi: {selected_interview_job.get('location','')}. Sumber: {selected_interview_job.get('source','Input manual')}.\nDESKRIPSI LOWONGAN:\n{prep_jd[:12000]}\nKonteks kandidat: sekitar 7 tahun pengalaman mining termasuk kepala produksi dan sekitar 7 tahun konstruksi/sipil. Jangan mengarang pencapaian kandidat.",
                    secret("GROQ_API_KEY")
                )
                st.session_state.interview_forecasts = st.session_state.get("interview_forecasts", {})
                st.session_state.interview_forecasts[context_id] = {
                    "label": selected_interview_label if interview_options else prep_role,
                    "result": result
                }
                st.session_state.interview_active_context = context_id
            except Exception as exc:
                st.error(f"Estimasi AI belum tersedia: {exc}")
    forecasts = st.session_state.get("interview_forecasts", {})
    if context_id in forecasts:
        st.markdown(f"### Hasil estimasi: {forecasts[context_id]['label']}")
        st.markdown(forecasts[context_id]["result"])
        st.caption("Estimasi ini berbasis isi lowongan dan pola rekrutmen umum, bukan jadwal resmi atau prediksi pasti perusahaan.")
    if forecasts:
        with st.expander("Riwayat estimasi lowongan yang sudah dianalisis", expanded=bool(uploaded_texts)):
            for saved_id, saved in forecasts.items():
                st.markdown(f"**{saved['label']}**")
                st.markdown(saved["result"])
                st.divider()
    with st.expander("Pertanyaan latihan dasar"):
        st.markdown("1. Ceritakan pengalaman memimpin tim lapangan.\n2. Bagaimana menjaga keselamatan dan target produksi?\n3. Ceritakan target yang tidak tercapai dan tindakan koreksi.\n4. Bagaimana mengendalikan biaya, produktivitas, dan kualitas?\n5. Ceritakan keputusan sulit yang pernah Anda ambil.")


with tab_tracker:
    st.subheader("Pantau setiap lamaran")
    st.caption("Tracker ini tersimpan selama sesi aplikasi. Unduh CSV secara berkala sebagai backup, lalu unggah kembali saat sesi baru.")
    tracker = st.session_state.application_tracker.copy()
    if tracker.empty:
        st.info("Belum ada lowongan. Tambahkan dari tab Pencarian peluang atau masukkan lamaran secara manual.")
    else:
        edited_tracker = st.data_editor(
            tracker, hide_index=True, use_container_width=True, num_rows="dynamic",
            column_config={
                "Status": st.column_config.SelectboxColumn("Status", options=STATUSES, required=True),
                "Link": st.column_config.LinkColumn("Link", display_text="Buka"),
                "Tanggal Lamar": st.column_config.TextColumn("Tanggal Lamar", help="Format YYYY-MM-DD"),
                "Tanggal Tindak Lanjut": st.column_config.TextColumn("Tanggal Tindak Lanjut", help="Format YYYY-MM-DD"),
                "Prioritas": st.column_config.SelectboxColumn("Prioritas", options=["Belum ditetapkan", "Tinggi", "Menengah", "Selektif"]),

            },
            key="tracker_editor",
        )
        st.session_state.application_tracker = edited_tracker
        counts = edited_tracker["Status"].value_counts()
        cols = st.columns(4)
        cols[0].metric("Target", int(counts.get("Target", 0)))
        cols[1].metric("Sudah melamar", int(counts.get("Applied", 0)))
        cols[2].metric("Interview", int(counts.get("Interview", 0)))
        cols[3].metric("Offer", int(counts.get("Offer", 0)))
    st.download_button(
        "⬇️ Backup tracker CSV",
        data=st.session_state.application_tracker.to_csv(index=False).encode("utf-8-sig"),
        file_name="job_hub_application_tracker.csv", mime="text/csv",
        use_container_width=True,
    )
    upload = st.file_uploader("Pulihkan tracker dari CSV", type=["csv"], key="tracker_upload")
    if upload is not None and st.button("Pulihkan data tracker"):
        try:
            restored = pd.read_csv(upload).fillna("")
            required = ["Posisi", "Perusahaan", "Lokasi", "Sumber", "Status", "Tanggal Lamar", "Kontak/HR", "Tindak Lanjut", "Tanggal Tindak Lanjut", "Prioritas", "Catatan", "Link"]
            legacy_required = required[:8] + required[-1:]
            if not set(legacy_required).issubset(restored.columns):
                st.error("Format CSV tidak sesuai dengan backup Job Hub.")
            else:
                for column in required:
                    if column not in restored.columns:
                        restored[column] = ""
                st.session_state.application_tracker = restored[required]
                st.success("Tracker berhasil dipulihkan. Buka ulang tab ini untuk melihat data.")
        except Exception as exc:
            st.error(f"File tidak dapat dibaca: {exc}")
    with st.expander("Tambah lamaran secara manual"):
        with st.form("manual_application"):
            manual_title = st.text_input("Nama posisi")
            manual_company = st.text_input("Perusahaan")
            manual_location = st.text_input("Lokasi")
            manual_url = st.text_input("URL lowongan")
            manual_status = st.selectbox("Status awal", STATUSES)
            submitted = st.form_submit_button("Simpan lamaran")
            if submitted:
                if not manual_title.strip() or not manual_company.strip():
                    st.error("Nama posisi dan perusahaan wajib diisi.")
                else:
                    current = st.session_state.application_tracker.copy()
                    current.loc[len(current)] = {
                        "Posisi": manual_title, "Perusahaan": manual_company,
                        "Lokasi": manual_location, "Sumber": "Manual",
                        "Status": manual_status, "Tanggal Lamar": "",
                        "Kontak/HR": "", "Tindak Lanjut": "", "Tanggal Tindak Lanjut": "",
                        "Prioritas": "Belum ditetapkan", "Catatan": "", "Link": manual_url,
                    }
                    st.session_state.application_tracker = current
                    st.success("Lamaran tersimpan di tracker.")


with tab_dashboard:
    st.subheader("Recruitment Pipeline Dashboard")
    pipeline = st.session_state.application_tracker.copy()
    if pipeline.empty:
        st.info("Tambahkan lowongan ke tracker untuk melihat pipeline.")
    else:
        counts = pipeline["Status"].value_counts()
        total = len(pipeline)
        applied = int(pipeline["Status"].isin(["Applied", "HR Screening", "Interview", "Technical Test", "Offer", "Rejected", "Withdrawn"]).sum())
        interviews = int(pipeline["Status"].isin(["Interview", "Technical Test", "Offer"]).sum())
        offers = int((pipeline["Status"] == "Offer").sum())
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Total peluang", total)
        k2.metric("Lamaran terkirim", applied)
        k3.metric("Interview / tes", interviews)
        k4.metric("Offer", offers)
        funnel = pd.DataFrame({"Tahap": STATUSES, "Jumlah": [int(counts.get(s, 0)) for s in STATUSES]})
        st.bar_chart(funnel.set_index("Tahap"))
        if applied:
            st.metric("Rasio interview terhadap lamaran", f"{interviews / applied * 100:.1f}%")
        st.dataframe(pipeline, hide_index=True, use_container_width=True,
                     column_config={"Link": st.column_config.LinkColumn("Lowongan", display_text="Buka")})
    followups = build_application_followup_queue(pipeline.to_dict("records"))
    st.markdown("**Follow-up Queue**")
    if followups:
        st.dataframe(pd.DataFrame(followups), hide_index=True, use_container_width=True,
                     column_config={"Link": st.column_config.LinkColumn("Lowongan", display_text="Buka")})
    else:
        st.info("Belum ada tindak lanjut aktif. Tambahkan tanggal lamaran atau tanggal follow-up pada tracker.")
    st.caption("Dashboard menghitung data tracker aktif. Data tetap berada di session state; unduh CSV untuk backup lintas sesi.")


with tab_psych:
    st.subheader("Psychometric Test & Assessment Center")
    st.write("Latihan bertahap untuk tipe asesmen yang umum digunakan dalam proses rekrutmen perusahaan nasional dan multinasional. Setiap tes objektif berisi 25 soal dengan penilaian dan pembahasan. Ini simulasi belajar, bukan tes resmi atau alat diagnosis psikologis.")
    category = st.selectbox("Pilih jenis latihan", list(PSYCHOMETRIC_BANK), key="psych_category")
    questions = PSYCHOMETRIC_BANK[category]
    category_notes = {
        "IQ Test (Penalaran Umum)": "Simulasi penalaran umum; bukan tes IQ klinis atau pengukuran IQ terstandar.",
        "EQ Test (Kecerdasan Emosional)": "Simulasi pengambilan keputusan terkait kesadaran emosi, empati, dan pengelolaan diri; bukan diagnosis psikologis.",
        "SQ Test (Kecerdasan Spiritual & Nilai)": "Refleksi nilai, integritas, makna, dan tanggung jawab; tidak menilai agama atau keyakinan tertentu.",
        "Pauli Test (Aritmetika & Ketelitian)": "Latihan aritmetika berulang dan ketelitian. Format ini versi latihan 25 soal, bukan administrasi Pauli resmi.",
        "Pemahaman Bangun Ruang": "Latihan visualisasi dan rumus bangun ruang: kubus, balok, tabung, bola, dan limas.",
        "Mining Operations – Advanced Assessment": "Tingkat lanjutan berbasis kasus operasi tambang: produksi, fleet, stripping ratio, fuel, availability, grade control, biaya, rekonsiliasi, dan keselamatan.",
        "Construction Project – Advanced Assessment": "Tingkat lanjutan berbasis kasus proyek konstruksi: quantity take-off, produktivitas, CPI/SPI, cash flow, VO, mutu, jadwal, dan K3.",
        "Investment & Financial Analysis – Advanced Assessment": "Tingkat lanjutan berbasis analisis investasi: laporan keuangan, rasio, valuasi, DCF, arus kas, portofolio, risiko, dan kualitas laba.",
    }
    if category in category_notes:
        st.info(category_notes[category])
    if "Advanced Assessment" in category:
        st.warning("Simulasi asesmen kerja tingkat lanjut. Gunakan asumsi yang tertulis di soal; pada pekerjaan nyata, selalu ikuti standar perusahaan, regulasi, dan prosedur site.")
    st.caption(f"{len(questions)} soal latihan · 25 soal per tes. Pilih jawaban terbaik, lalu kirim untuk melihat hasil dan pembahasan setiap soal.")
    with st.form("psychometric_practice_form"):
        answers = []
        for qi, question in enumerate(questions):
            st.markdown(f"**{qi + 1}. {question['q']}**")
            answers.append(st.radio("Pilih jawaban", question["o"], key=f"psych_{category}_{qi}", index=None, label_visibility="collapsed"))
        submitted_test = st.form_submit_button("Periksa jawaban", type="primary", use_container_width=True)
    if submitted_test:
        if any(answer is None for answer in answers):
            st.warning("Jawab semua soal terlebih dahulu agar hasil latihan dapat dihitung.")
        else:
            score = sum(1 for answer, question in zip(answers, questions) if answer == question["o"][question["a"]])
            result_payload = {"category": category, "score": score, "total": len(questions), "answers": answers}
            st.session_state["psych_result"] = result_payload
            st.session_state.setdefault("psych_results_by_category", {})[category] = result_payload
    result = st.session_state.get("psych_results_by_category", {}).get(category) or st.session_state.get("psych_result")
    if result and result["category"] == category:
        pct_score = result["score"] / result["total"] * 100
        st.metric("Hasil latihan", f"{result['score']} / {result['total']}", f"{pct_score:.0f}% benar")
        if category.startswith("EQ") or category.startswith("SQ") or category.startswith("IQ"):
            st.caption("Interpretasikan skor sebagai hasil latihan pada soal ini saja, bukan ukuran kecerdasan, karakter, atau kondisi psikologis yang tervalidasi.")
        for qi, question in enumerate(questions):
            chosen = result["answers"][qi]
            correct = chosen == question["o"][question["a"]]
            st.markdown(("✅ " if correct else "❌ ") + f"**Soal {qi + 1} — {'Benar' if correct else 'Perlu diperbaiki'}**")
            st.write(f"Jawaban Anda: **{chosen}**")
            st.write(f"Jawaban benar: **{question['o'][question['a']]}**")
            st.write(f"Pembahasan: {question['e']}")
    with st.expander("Personality & Work-Style Assessment — refleksi mandiri"):
        st.write("Tes kepribadian kerja biasanya tidak memiliki jawaban benar atau salah. Jawablah secara jujur dan konsisten; jangan mencoba menebak profil yang dianggap disukai perusahaan.")
        for prompt in ["Saya tetap mengikuti prosedur keselamatan meskipun berada di bawah tekanan target.", "Saya nyaman menerima umpan balik dan memperbaiki cara kerja.", "Saya memeriksa kembali angka dan dokumen sebelum menyerahkannya.", "Saya dapat bekerja sama dengan tim lintas fungsi.", "Saya berani menyampaikan risiko atau ketidaksesuaian secara profesional."]:
            st.write("**" + prompt + "**")
            st.select_slider("Tingkat kesesuaian", options=["Sangat tidak sesuai", "Tidak sesuai", "Netral", "Sesuai", "Sangat sesuai"], key="personality_" + str(abs(hash(prompt))))
    with st.expander("Jenis asesmen lain yang dapat ditemui"):
        st.markdown("- **Mechanical / spatial reasoning:** pemahaman bentuk, rotasi, komponen, dan prinsip mekanika dasar.\n- **Work sample / job simulation:** simulasi tugas sesuai posisi, misalnya analisis produksi, laporan proyek, atau studi kasus bisnis.\n- **In-basket exercise:** memprioritaskan email, masalah operasional, dan keputusan dalam waktu terbatas.\n- **Group discussion / leaderless group discussion:** komunikasi, kolaborasi, argumentasi, dan kepemimpinan.\n- **Structured interview & competency assessment:** pengalaman berbasis kompetensi dan metode STAR.")
    st.info("Skor latihan hanya menunjukkan hasil pada kumpulan soal ini. Format, tingkat kesulitan, batas waktu, dan standar kelulusan berbeda antarperusahaan.")


with tab_strategy:
    st.subheader("Rencana pencarian yang terarah")
    st.markdown("""
**Dua jalur pencarian yang realistis**

- **Jalur utama — mining/operasional dan konstruksi:** manfaatkan rekam jejak kepemimpinan produksi, operasi lapangan, dan pengalaman proyek. Ini jalur dengan bukti pengalaman paling kuat.
- **Jalur transisi — finance/investment:** targetkan posisi yang relevan dengan kemampuan yang sedang dibangun, seperti investment operations, junior research analyst, atau financial analyst. Jangan mengklaim pengalaman investasi profesional yang belum dimiliki.

**Rutinitas harian yang disarankan**
1. Cari 2–3 variasi jabatan, bukan hanya satu kata kunci.
2. Tinjau persyaratan wajib, lokasi, senioritas, dan kompensasi sebelum melamar.
3. Prioritaskan 3–5 lamaran berkualitas; sesuaikan CV untuk setiap kelompok jabatan.
4. Catat setiap lamaran, nama HR/recruiter, tanggal, dan tindak lanjut.
5. Evaluasi respons setiap akhir minggu: lamaran, screening, interview, dan penawaran.
""")
    st.markdown("**Kata kunci alternatif**")
    st.write("Mining: Production Manager · Mine Superintendent · Mining Operations Manager · Plant Manager · Site Manager")
    st.write("Construction: Construction Manager · Civil Project Manager · Project Manager · Project Control Manager")
    st.write("Finance: Junior Equity Research Analyst · Investment Operations Analyst · Financial Analyst · Investment Associate")
    st.warning("Aplikasi ini membantu pencarian dan pengelolaan lamaran. Ketersediaan lowongan bergantung pada API/situs sumber; tidak ada jaminan perekrutan atau pengiriman lamaran otomatis.")
