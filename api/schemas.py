from typing import Annotated, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class ClaudeWindow(BaseModel):
    # Bagian jatah yang sudah terpakai, 0 sampai 1
    used: float
    resets_at: int


class ClaudeUsage(BaseModel):
    """Token sejak aplikasi dibuka dan jatah langganan per jendela waktu, misal five_hour dan seven_day."""
    input_tokens: int
    output_tokens: int
    windows: Dict[str, ClaudeWindow]
    checked_at: Optional[float] = None


class HealthResponse(BaseModel):
    status: str
    gemini_configured: bool
    version: str = "1.0.0"
    # ready, cooldown, unavailable, no_key, bad_key, region, atau offline
    ai_state: str = "no_key"
    # Penyebab dan langkah perbaikan saat Gemini belum bisa dipakai
    ai_message: str = ""
    active_model: Optional[str] = None
    retry_in: Optional[int] = None
    # Lokasi .env yang dibaca backend, ditampilkan di UI saat API key belum disetel
    env_file: Optional[str] = None
    # Claude bisa dipilih sebagai mesin tulis, hanya di mode dev
    claude_available: bool = False
    claude_usage: Optional[ClaudeUsage] = None


class PaperItem(BaseModel):
    id: str
    title: str
    authors: List[str]
    year: Optional[int] = None
    venue: Optional[str] = None
    doi: Optional[str] = None
    pdf_url: Optional[str] = None
    abstract: Optional[str] = None
    scholar_url: Optional[str] = None
    is_ut_bmp: bool = False
    volume: Optional[str] = None
    issue: Optional[str] = None
    pages: Optional[str] = None
    page_info: Optional[str] = None


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=3, description="Topik atau kata kunci tugas kuliah")
    limit: int = Field(default=5, ge=1, le=10)


class SearchResponse(BaseModel):
    success: bool
    total: int
    query_used: str = ""
    message: str = ""
    papers: List[PaperItem]


class AnswerSpec(BaseModel):
    """Bentuk jawaban yang diminta dosen, hasil deteksi lembar soal yang bisa dikoreksi pengguna."""
    question_count: Optional[int] = Field(None, ge=1, le=50)
    answer_type: Optional[Literal["uraian", "terjemahan", "jawaban_singkat", "esai", "makalah", "jawaban_bernomor"]] = None
    needs_citations: Optional[bool] = None
    answer_language: Optional[Literal["id", "en"]] = None
    word_limit: Optional[int] = Field(None, ge=50, le=10000)
    # Batas bawah total dari dosen, misal 'minimal 800 kata'. Jawaban yang kurang dikembangkan otomatis.
    word_min: Optional[int] = Field(None, ge=50, le=10000)
    # Batas kata tiap butir sesuai urutan soal. word_limit berisi totalnya.
    # None berarti butir itu tanpa batas atas, misal dosen hanya menulis 'at least 200 words'
    item_word_limits: Optional[List[Optional[Annotated[int, Field(ge=10, le=5000)]]]] = Field(None, max_length=50)
    # Urutan bagian wajib dari format penulisan dosen, misal Pendahuluan, Pembahasan, Kesimpulan
    required_sections: Optional[List[Annotated[str, Field(min_length=1, max_length=60)]]] = Field(None, max_length=12)


class WriterChoice(BaseModel):
    """Mesin penulis naskah pilihan pengguna. Model dan effort hanya berlaku untuk Claude."""
    engine: Literal["gemini", "claude"] = "gemini"
    claude_model: Literal["haiku", "sonnet", "opus"] = "sonnet"
    claude_effort: Literal["low", "medium", "high"] = "medium"


class GenerateRequest(WriterChoice):
    topic: str = Field(..., min_length=3)
    format_type: str = Field(default="otomatis", description="otomatis, esai, makalah, mengalir, atau bernomor")
    target_length: str = Field(default="sedang", description="ringkas, sedang, panjang, atau kustom")
    target_words: int = Field(default=1000, ge=200, le=5000, description="Target jumlah kata total")
    paragraph_depth: str = Field(default="standar", description="ringkas atau elaboratif")
    tone: str = Field(default="akademis formal")
    # Kosong berarti tugas dikerjakan tanpa rujukan, misal soal terjemahan
    paper_ids: List[str] = Field(default_factory=list)
    custom_instructions: Optional[str] = None
    answer_spec: Optional[AnswerSpec] = None
    # Identitas mahasiswa untuk kop naskah, tanda tangan, dan nama berkas
    student_name: str = Field(default="", max_length=100)
    student_id: str = Field(default="", max_length=30)
    course_name: str = Field(default="", max_length=150)
    # False: kutipan langsung cukup bertanda petik tanpa sitasi kurung, misal (Cather, 1896, hlm. 5)
    quote_citations: bool = False
    # list_only: rujukan cukup di daftar pustaka, badan naskah tanpa sitasi seperti (Prakosa, 2022). Sering diminta di forum Tuton.
    citation_style: Literal["in_text", "list_only"] = "in_text"    # Jenis tugas dari layar sambutan. Kosong berarti klien lama, prompt tidak diberi konteks kampus.
    task_type: Optional[Literal["ut-diskusi", "ut-tugas", "umum"]] = None


class EvidenceItem(BaseModel):
    paper_id: str
    title: str
    authors: str
    year: Optional[int] = None
    venue: Optional[str] = None
    doi: Optional[str] = None
    has_full_pdf: bool = True
    citation_count: int = 0
    snippets: List[dict] = []


class GenerateResponse(BaseModel):
    success: bool
    task_id: str
    title: str
    word_count: int
    sections: List[dict]
    references: List[dict]
    evidence: Optional[List[EvidenceItem]] = None
    identity_lines: List[str] = []
    # Bahasa naskah dari generator, dipakai frontend untuk judul daftar pustaka
    language: Optional[str] = None
    # Judul rujukan terpilih yang isinya tidak terbaca, jadi tidak dipakai dan tidak masuk daftar pustaka
    skipped_sources: List[str] = []
    # Hal yang perlu dicek pengguna walau naskah berhasil ditulis
    warnings: List[str] = []


class TaskSummary(BaseModel):
    task_id: str
    title: str
    course_name: str = ""
    task_type: Optional[str] = None
    # Dipakai UI untuk tahu apakah soal di kotak ketik sudah aman tersimpan di riwayat
    topic: str = ""
    word_count: int = 0
    # Detik epoch terakhir kali naskah disimpan
    saved_at: float


class TaskListResponse(BaseModel):
    tasks: List[TaskSummary]


class TaskDetailResponse(GenerateResponse):
    """Naskah tersimpan beserta setelan pembuatannya. Setelan yang kosong berarti tugas dibuat versi lama."""
    topic: str = ""
    guidelines: str = ""
    answer_spec: dict = {}
    course_name: str = ""
    task_type: Optional[str] = None
    tone: str = ""
    quote_citations: bool = True
    citation_style: str = "in_text"
    format_type: Optional[str] = None
    target_length: Optional[str] = None
    target_words: Optional[int] = None
    paragraph_depth: Optional[str] = None


class ManualModuleRequest(BaseModel):
    module_title: str = Field(..., min_length=3, max_length=300, description="Judul naskah, bab buku, cerpen, atau kode modul UT")
    author: Optional[str] = Field(None, max_length=200)
    year: Optional[int] = Field(None, ge=1000, le=2100)
    publisher_or_venue: Optional[str] = Field(None, max_length=200, description="Penerbit atau nama majalah, teks bebas")
    page_or_ref: Optional[str] = Field(None, max_length=100)
    content_text: str = Field(..., min_length=15, max_length=2_000_000, description="Teks bahan bacaan dari dosen")


class PublicationLookupRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=300)
    author: Optional[str] = Field(None, max_length=200)


class PublicationSource(BaseModel):
    title: str
    uri: str


class PublicationLookupResponse(BaseModel):
    """Saran info terbit dari pencarian web. Pengguna tetap mengecek sebelum dipakai di daftar pustaka."""
    found: bool
    author: Optional[str] = None
    year: Optional[int] = None
    venue: Optional[str] = None
    note: str = ""
    sources: List[PublicationSource] = []


class ParseReadingDocResponse(BaseModel):
    success: bool
    filename: str = ""
    text: str = ""
    char_count: int = 0
    message: str = ""


class UTCourseDetail(BaseModel):
    kode: str
    nama: str
    edisi: str
    formatted_title: str


class UTCourseLookupResponse(BaseModel):
    found: bool
    exact: bool = False
    course: Optional[UTCourseDetail] = None
    suggestions: List[UTCourseDetail] = []


class ExtractScreenshotRequest(BaseModel):
    image_base64: Optional[str] = Field(None, description="Base64 encoded image dari clipboard atau file")
    image_data: Optional[str] = Field(None, description="Alias image_base64")
    mime_type: Optional[str] = "image/png"

    @property
    def raw_data(self) -> str:
        return (self.image_base64 or self.image_data or "").strip()


class ExtractScreenshotResponse(BaseModel):
    success: bool
    extracted_text: str = ""
    message: str = ""


class WebQuestionImage(BaseModel):
    data_base64: str
    mime: str = "image/png"


class ParseQuestionWebRequest(BaseModel):
    """Soal yang dibaca dari halaman Tuton. Gambar ke-n ditandai [[GAMBAR_n]] di text."""
    title: str = Field("", max_length=300)
    text: str = Field(..., min_length=3, max_length=60000)
    images: List[WebQuestionImage] = Field(default_factory=list, max_length=12)


class SetupSuggestion(BaseModel):
    """Saran sumber jawaban dan gaya bahasa dari isi soal. None berarti ikut bawaan jenis tugas."""
    mode: Optional[Literal["forum", "bahan", "jurnal", "rujukan"]] = None
    tone: Optional[str] = None
    kind: str = ""


class DetectQuestionRequest(BaseModel):
    text: str = Field(..., min_length=3, max_length=60000)
    guidelines: str = Field("", max_length=60000)


class DetectQuestionResponse(BaseModel):
    answer_spec: AnswerSpec
    suggestion: SetupSuggestion


class ParseQuestionDocResponse(BaseModel):
    success: bool
    filename: str = ""
    file_type: str = ""
    text: str = ""
    questions: Optional[str] = ""
    detected_guidelines: Optional[str] = ""
    char_count: int = 0
    detected_course_code: Optional[str] = None
    word_count_hint: Optional[int] = None
    answer_spec: Optional[AnswerSpec] = None
    answer_spec_source: Optional[str] = None
    suggestion: Optional[SetupSuggestion] = None
    # Soal terbaca, tapi sebagian bantuan AI gagal
    notice: str = ""
    message: str = ""







class SectionEdit(BaseModel):
    heading: str = Field(default="", max_length=500)
    content: str = Field(..., min_length=1, max_length=50000)


class TaskEditRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    sections: List[SectionEdit] = Field(..., min_length=1, max_length=60)


class SectionRewriteRequest(WriterChoice):
    # Arahan opsional dari pengguna, misal "lebih santai" atau "persingkat"
    instruction: str = Field(default="", max_length=500)
    # Nomor paragraf di bagian itu, mulai 0. Kosong berarti seluruh bagian ditulis ulang.
    paragraph: Optional[int] = Field(default=None, ge=0, le=200)
    # Arahan cepat dari tombol pilihan. Teks perintahnya disusun di server supaya konsisten.
    presets: List[Literal["clarify", "example", "natural", "formal"]] = Field(default_factory=list, max_length=4)
    length: Literal["same", "shorter", "longer"] = "same"


class TaskUpdateResponse(BaseModel):
    title: str
    sections: List[dict]
    word_count: int
    warnings: List[str] = []


class SavedModuleItem(BaseModel):
    id: str
    filename: str
    title: str
    authors: List[str] = Field(default_factory=list)
    year: Optional[int] = None
    venue: Optional[str] = None
    source_status: Optional[str] = None
    chunk_count: int = 0
    char_count: int = 0
    abstract: Optional[str] = None
    file_path: Optional[str] = None


class SavedModuleListResponse(BaseModel):
    success: bool = True
    total: int = 0
    modules: List[SavedModuleItem] = Field(default_factory=list)


class LoadSavedModuleRequest(BaseModel):
    module_id: str = Field(..., min_length=1, description="ID modul atau nama berkas modul yang tersimpan")
