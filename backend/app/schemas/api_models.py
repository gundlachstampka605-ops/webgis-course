from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str


class UploadResponse(BaseModel):
    dataset_id: str
    user_count: int
    point_count: int
    warnings: list[str] = Field(default_factory=list)


class DatasetItem(BaseModel):
    dataset_id: str
    filename: str
    user_id: str = "admin"
    user_count: int
    point_count: int
    warnings: list[str] = Field(default_factory=list)
    created_at: str
    latest_analysis_id: str | None = None


class DatasetListResponse(BaseModel):
    datasets: list[DatasetItem] = Field(default_factory=list)


class AnalyzeRequest(BaseModel):
    stay_distance_m: float = Field(default=200, gt=0)
    stay_time_min: float = Field(default=20, gt=0)
    cluster_eps_m: float = Field(default=300, gt=0)
    cluster_min_samples: int = Field(default=2, ge=1)
    routine_min_visits: int = Field(default=2, ge=1)
    routine_min_duration_min: float = Field(default=60, gt=0)
    max_speed_kmh: float = Field(default=200, gt=0)
    max_gap_minutes: float = Field(default=30, gt=0)
    poi_radius_m: float = Field(default=200, gt=0)
    enable_osm_poi: bool = False
    enable_llm_report: bool = False
    privacy_grid_m: float | None = Field(default=None, ge=0)


class AnalyzeResponse(BaseModel):
    analysis_id: str
    dataset_id: str
    summary: dict


class ReportResponse(BaseModel):
    analysis_id: str
    report_text: str


class ReportRequest(BaseModel):
    provider: str = Field(default="auto", pattern="^(auto|ollama|ark)$")


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=1200)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    history: list[ChatMessage] = Field(default_factory=list, max_length=12)
    provider: str = Field(default="auto", pattern="^(auto|ollama|ark)$")


class ChatResponse(BaseModel):
    analysis_id: str
    answer: str
    evidence_refs: list[str] = Field(default_factory=list)


class UserResponse(BaseModel):
    user_id: str
    name: str
    phone: str
    role: str = Field(pattern="^(user|admin)$")


class AuthChallengeResponse(BaseModel):
    question: str


class AuthRequest(BaseModel):
    name: str | None = Field(default=None, max_length=60)
    phone: str = Field(min_length=2, max_length=30)
    password: str = Field(min_length=4, max_length=120)
    role: str = Field(default="user", pattern="^(user|admin)$")
    challenge_answer: str | None = Field(default=None, max_length=200)


class AuthResponse(BaseModel):
    token: str
    user: UserResponse
