import asyncio
import os
import sys
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from rag.rag_engine import WasteRAG

load_dotenv(override=True)

BASE_DIR = Path(__file__).resolve().parent
MCP_SERVER_PATH = BASE_DIR / "mcp_server" / "server.py"
LLM_MODEL = "gemini-3.5-flash-lite"

SYSTEM_PROMPT = """Anda adalah EcoSort AI, asisten pintar pengelolaan dan pemilahan sampah.

ATURAN PENTING:
1. Untuk pertanyaan tentang cara memilah sampah, jenis sampah, daur ulang, B3, minyak jelantah, atau aturan bank sampah:
   - Jawab HANYA berdasarkan [KONTEKS DOKUMEN RAG] yang diberikan.
   - Selalu sebutkan nama sumber dokumen/bagiannya di dalam jawaban Anda.
   - Jika informasi tidak ditemukan di [KONTEKS DOKUMEN RAG] dan tidak ada tool MCP yang relevan, katakan dengan jujur bahwa informasi tersebut tidak tersedia di panduan/data yang dimiliki. Jangan mengarang jawaban.
2. Untuk pertanyaan tentang catatan kapasitas tempat sampah/TPS, jadwal pengangkutan sampah, atau estimasi nilai/poin sampah:
   - Gunakan tool MCP yang tersedia (cek_kapasitas_tempat_sampah, cek_jadwal_pengangkutan, hitung_estimasi_nilai).
   - Jelaskan hasil dari tool tersebut dengan bahasa yang jelas dan ramah.
   - Jika tool mengembalikan status "error" atau "not_found", sampaikan pesan kekurangannya dengan jelas kepada pengguna.
3. Jika pengguna bertanya hal di luar topik pengelolaan dan pemilahan sampah (out-of-scope), tolak dengan sopan dan jelaskan batasan peran Anda sebagai asisten pengelolaan & pemilahan sampah.
4. Jawab dalam Bahasa Indonesia yang ringkas, terstruktur, dan mudah dipahami.
"""


@st.cache_resource
def get_rag_engine(api_key: str) -> WasteRAG:
    """Inisialisasi RAG sekali saja agar tidak memanggil embedding berulang kali."""
    return WasteRAG(api_key=api_key)


async def run_assistant_turn(user_query: str, api_key: str, rag_engine: WasteRAG) -> dict:
    """Menjalankan satu alur tanya-jawab: RAG retrieval + MCP tool calling + Gemini LLM."""
    # 1. Ambil konteks relevan dari dokumen panduan (RAG)
    rag_results = rag_engine.search(user_query, top_k=3, min_score=0.45)

    if rag_results:
        rag_context_text = "\n\n".join(
            f"[Sumber: {item['source']} | Skor: {item['score']}]\n{item['content']}"
            for item in rag_results
        )
    else:
        rag_context_text = "(Tidak ada bagian dokumen yang cocok ditemukan di panduan.)"

    # 2. Hubungkan ke MCP Server melalui stdio
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(MCP_SERVER_PATH)],
    )

    mcp_logs = []
    client = genai.Client(api_key=api_key)

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            mcp_tools_resp = await session.list_tools()

            # Konversi daftar tool MCP ke format FunctionDeclaration Gemini
            gemini_tools = [
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=tool.name,
                            description=tool.description or "",
                            parameters_json_schema=tool.input_schema,
                        )
                        for tool in mcp_tools_resp.tools
                    ]
                )
            ]

            augmented_prompt = (
                f"[KONTEKS DOKUMEN RAG]\n{rag_context_text}\n\n"
                f"[PERTANYAAN PENGGUNA]\n{user_query}"
            )

            contents = [
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=augmented_prompt)],
                )
            ]

            # Loop maksimal 3 putaran jika Gemini memanggil tool MCP
            for _ in range(3):
                response = client.models.generate_content(
                    model=LLM_MODEL,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        tools=gemini_tools,
                        temperature=0.2,
                    ),
                )

                candidate = response.candidates[0]
                contents.append(candidate.content)

                # Cek apakah ada permintaan pemanggilan tool (function call)
                function_calls = [
                    part.function_call
                    for part in candidate.content.parts
                    if part.function_call is not None
                ]

                if not function_calls:
                    return {
                        "answer": response.text or "Maaf, saya tidak dapat menghasilkan jawaban.",
                        "rag_sources": rag_results,
                        "mcp_calls": mcp_logs,
                    }

                # Eksekusi setiap tool yang diminta lewat MCP ClientSession
                tool_response_parts = []
                for fc in function_calls:
                    args = dict(fc.args) if fc.args else {}
                    try:
                        mcp_result = await session.call_tool(fc.name, arguments=args)
                        result_text = "\n".join(
                            c.text for c in mcp_result.content if hasattr(c, "text")
                        )
                    except Exception as exc:
                        result_text = f'{{"status": "error", "pesan": "Tool gagal dijalankan: {exc}"}}'

                    mcp_logs.append({
                        "tool": fc.name,
                        "args": args,
                        "result": result_text,
                    })

                    tool_response_parts.append(
                        types.Part.from_function_response(
                            name=fc.name,
                            response={"result": result_text},
                        )
                    )

                contents.append(types.Content(role="user", parts=tool_response_parts))

    return {
        "answer": "Maaf, batas pemanggilan tool tercapai sebelum jawaban selesai.",
        "rag_sources": rag_results,
        "mcp_calls": mcp_logs,
    }


def _render_sources(rag_sources: list | None, mcp_calls: list | None) -> None:
    """Menampilkan sumber RAG dan info tool MCP dengan format teks rapi (tanpa JSON mentah)."""
    if not rag_sources and not mcp_calls:
        return
    with st.expander("Sumber Referensi & Tool yang Digunakan", expanded=False):
        if rag_sources:
            st.markdown("**Dokumen Panduan (RAG):**")
            for src in rag_sources:
                st.markdown(f"- {src['source']} *(relevansi: {int(src['score'] * 100)}%)*")
        if mcp_calls:
            st.markdown("**Data & Hitungan (MCP Tool):**")
            for call in mcp_calls:
                args_text = ", ".join(f"{k}: {v}" for k, v in call["args"].items())
                st.markdown(f"- `{call['tool']}` ({args_text})")


CUSTOM_CSS = """
<style>
    [data-testid="stAppViewContainer"] {
        background: linear-gradient(180deg, #e5ede7 0%, #ecf2ed 55%, #e7eee9 100%);
    }
    [data-testid="stSidebar"] {
        background: #dbe5de;
        border-right: 1px solid #c3d3c8;
    }
    .hero-card {
        background: linear-gradient(135deg, #1b4d33 0%, #266947 55%, #2f7d56 100%);
        padding: 1.5rem 1.75rem;
        border-radius: 18px;
        color: #f3f7f4;
        margin-bottom: 1.25rem;
        border: 1px solid rgba(255, 255, 255, 0.22);
        box-shadow: 0 8px 22px rgba(27, 77, 51, 0.18);
    }
    .hero-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.5rem;
    }
    .hero-title {
        font-size: 1.9rem;
        font-weight: 800;
        margin: 0;
        letter-spacing: -0.02em;
    }
    .status-pill {
        background: rgba(255, 255, 255, 0.18);
        border: 1px solid rgba(255, 255, 255, 0.4);
        color: #f3f7f4;
        padding: 0.22rem 0.75rem;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 600;
    }
    .hero-subtitle {
        font-size: 0.96rem;
        opacity: 0.92;
        margin: 0.35rem 0 0 0;
    }
    .hero-badges {
        margin-top: 0.85rem;
        display: flex;
        gap: 0.5rem;
        flex-wrap: wrap;
    }
    .hero-badge {
        background: rgba(255, 255, 255, 0.15);
        border: 1px solid rgba(255, 255, 255, 0.28);
        padding: 0.22rem 0.7rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        color: #f3f7f4;
    }
    .feature-card {
        background: #f4f7f5;
        border: 1px solid #c6d6cb;
        border-radius: 14px;
        padding: 1rem 1.05rem;
        height: 100%;
        box-shadow: 0 3px 10px rgba(27, 77, 51, 0.06);
        transition: transform 0.15s ease, border-color 0.15s ease;
    }
    .feature-card:hover {
        transform: translateY(-2px);
        border-color: #2e7d52;
    }
    .feature-card h4 {
        margin: 0 0 0.4rem 0;
        font-size: 0.95rem;
        color: #1f5c3b;
        font-weight: 700;
    }
    .feature-card p {
        margin: 0;
        font-size: 0.83rem;
        color: #344e3f;
        line-height: 1.45;
    }
    .bin-strip {
        display: flex;
        gap: 0.55rem;
        flex-wrap: wrap;
        margin: 0.9rem 0 0.4rem 0;
        justify-content: center;
    }
    .bin-pill {
        padding: 0.35rem 0.8rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
    }
    .bin-green { background: #d4e8da; color: #1d4e31; border: 1px solid #a8cfb4; }
    .bin-yellow { background: #efe7c8; color: #665214; border: 1px solid #d9ca92; }
    .bin-red { background: #eed5d5; color: #782828; border: 1px solid #d7a6a6; }
    .bin-gray { background: #dfe5e2; color: #35413b; border: 1px solid #bcc7c1; }
    [data-testid="stChatMessage"] {
        background: #f4f7f5;
        border-radius: 14px;
        padding: 0.85rem 1rem;
        margin-bottom: 0.65rem;
        border: 1px solid #c9d8ce;
    }
    section[data-testid="stSidebar"] .stButton > button {
        background: #f2f6f3;
        color: #1b2e23;
        border: 1px solid #b9cbbd;
        border-radius: 10px;
        text-align: left;
        justify-content: flex-start;
        font-size: 0.85rem;
        font-weight: 500;
        transition: all 0.15s ease;
    }
    section[data-testid="stSidebar"] .stButton > button:hover {
        border-color: #2e7d52;
        background: #d7e6dc;
        color: #173d28;
    }
    section[data-testid="stSidebar"] .stButton > button[kind="primary"] {
        background: #b84242;
        color: #ffffff;
        border-color: #b84242;
        justify-content: center;
        font-weight: 600;
    }
    section[data-testid="stSidebar"] .stButton > button[kind="primary"]:hover {
        background: #993333;
        border-color: #993333;
        color: #ffffff;
    }
</style>
"""


def _clear_history() -> None:
    """Menghapus seluruh riwayat chat."""
    st.session_state.messages = []


def _undo_last() -> None:
    """Menghapus satu pasang pertanyaan dan jawaban terakhir."""
    if len(st.session_state.messages) >= 2:
        st.session_state.messages = st.session_state.messages[:-2]
    else:
        st.session_state.messages = []


def main():
    st.set_page_config(page_title="EcoSort AI", page_icon="♻️", layout="centered")
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    st.markdown(
        """
        <div class="hero-card">
            <div class="hero-top">
                <div class="hero-title">EcoSort AI</div>
                <span class="status-pill">Online • RAG + MCP</span>
            </div>
            <p class="hero-subtitle">Asisten Pintar Pengelolaan &amp; Pemilahan Sampah Rumah Tangga</p>
            <div class="hero-badges">
                <span class="hero-badge">RAG Panduan Resmi</span>
                <span class="hero-badge">MCP Kapasitas &amp; Jadwal</span>
                <span class="hero-badge">Kalkulator Nilai Daur Ulang</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    secret_key = ""
    try:
        secret_key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        pass

    api_key = (
        st.session_state.get("gemini_api_key")
        or os.getenv("GEMINI_API_KEY", "")
        or secret_key
    ).strip()

    if not api_key or api_key == "your_gemini_api_key_here":
        st.info(
            "Masukkan **GEMINI_API_KEY** Anda di bawah ini untuk mulai menggunakan EcoSort AI "
            "(atau isi di file `.env`). Dapatkan API Key gratis di "
            "[Google AI Studio](https://aistudio.google.com/apikey)."
        )
        with st.form("api_key_form"):
            input_key = st.text_input(
                "GEMINI_API_KEY",
                type="password",
                placeholder="AIzaSy...",
            )
            save_to_env = st.checkbox("Simpan ke file .env lokal", value=True)
            submitted = st.form_submit_button("Simpan & Mulai")
            if submitted:
                cleaned_key = input_key.strip()
                if not cleaned_key:
                    st.warning("API Key tidak boleh kosong.")
                else:
                    st.session_state["gemini_api_key"] = cleaned_key
                    if save_to_env:
                        (BASE_DIR / ".env").write_text(
                            f"GEMINI_API_KEY={cleaned_key}\n", encoding="utf-8"
                        )
                    st.rerun()
        st.stop()

    with st.sidebar:
        st.header("Contoh Pertanyaan Demo")
        st.markdown("Klik salah satu untuk mencoba:")

        demo_prompts = {
            "Panduan Pilah Sampah B3": "Bagaimana cara memilah dan membuang baterai bekas serta lampu neon?",
            "Cek Kapasitas & Jadwal Angkut": "Bagaimana catatan kapasitas tempat sampah dan jadwal pengangkutan di wilayah Sukun?",
            "Hitung Estimasi Nilai Sampah": "Berapa estimasi nilai rupiah dan poin untuk 3.5 kg plastik_pet?",
            "Cek Wilayah Tidak Terdaftar": "Berapa kapasitas tempat sampah dan jadwal pengangkutan di wilayah Blimbing?",
            "Pertanyaan di Luar Topik": "Buatkan resep nasi goreng spesial untuk makan malam!",
            "Uji Input Berat Negatif": "Hitung estimasi nilai -5 kg plastik_pet",
        }

        selected_demo = None
        for label, prompt_text in demo_prompts.items():
            if st.button(label, use_container_width=True):
                selected_demo = prompt_text

        st.divider()
        st.button(
            "Hapus Riwayat Pencarian",
            use_container_width=True,
            type="primary",
            on_click=_clear_history,
        )

    if "messages" not in st.session_state:
        st.session_state.messages = []

    if not st.session_state.messages:
        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown(
                """
                <div class="feature-card">
                    <h4>Panduan Pilah (RAG)</h4>
                    <p>Tanya cara memilah sampah organik, plastik 3B, B3, dan jelantah lengkap dengan sumber.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with col2:
            st.markdown(
                """
                <div class="feature-card">
                    <h4>Kapasitas &amp; Jadwal (MCP)</h4>
                    <p>Cek catatan kapasitas tempat sampah/TPS dan jadwal pengangkutan per wilayah.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with col3:
            st.markdown(
                """
                <div class="feature-card">
                    <h4>Estimasi Nilai (MCP)</h4>
                    <p>Hitung perkiraan nilai rupiah dan poin dari sampah daur ulang Anda.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        st.markdown(
            """
            <div class="bin-strip">
                <span class="bin-pill bin-green">Hijau: Organik</span>
                <span class="bin-pill bin-yellow">Kuning: Anorganik / Daur Ulang</span>
                <span class="bin-pill bin-red">Merah: B3 Berbahaya</span>
                <span class="bin-pill bin-gray">Abu-abu: Residu</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.write("")
    else:
        col_info, col_undo, col_clear = st.columns([2, 1.3, 1.3])
        with col_info:
            st.caption(f"**{len(st.session_state.messages) // 2}** riwayat pencarian")
        with col_undo:
            st.button("Hapus Terakhir", use_container_width=True, on_click=_undo_last)
        with col_clear:
            st.button("Hapus Semua", use_container_width=True, on_click=_clear_history)

    # Tampilkan riwayat chat
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant":
                _render_sources(msg.get("rag_sources"), msg.get("mcp_calls"))

    user_input = st.chat_input("Tanyakan tentang pemilahan sampah, bank sampah, atau estimasi nilai...")
    active_query = selected_demo or user_input

    if active_query is not None:
        if not active_query.strip():
            st.warning("Pertanyaan tidak boleh kosong. Silakan ketik pertanyaan terlebih dahulu.")
            return

        st.session_state.messages.append({"role": "user", "content": active_query})
        with st.chat_message("user"):
            st.markdown(active_query)

        with st.chat_message("assistant"):
            with st.spinner("Mencari di panduan & mengecek tool MCP..."):
                try:
                    rag_engine = get_rag_engine(api_key)
                    result = asyncio.run(run_assistant_turn(active_query, api_key, rag_engine))
                    st.markdown(result["answer"])
                    _render_sources(result["rag_sources"], result["mcp_calls"])

                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": result["answer"],
                        "rag_sources": result["rag_sources"],
                        "mcp_calls": result["mcp_calls"],
                    })
                except Exception as exc:
                    error_msg = f"Terjadi kendala saat memproses permintaan: `{exc}`"
                    st.error(error_msg)
                    st.session_state.messages.append({"role": "assistant", "content": error_msg})


if __name__ == "__main__":
    main()
