"""Database models — all Part G entities."""

from app.models.assessment import (
    AssessmentAttempt,
    AssessmentDefinition,
    AssessmentResult,
    AssessmentType,
    AttemptAnswer,
    QuestionBank,
    QuestionForm,
    QuestionSource,
    QuestionStatus,
    ReassessmentSchedule,
)
from app.models.assessment import (
    QuestionType as BankQuestionType,
)
from app.models.audit_log import AuditLog
from app.models.browser import BrowserEnrollment, BrowserSecurityEvent
from app.models.campaign import Campaign, CampaignStatus, DeliveryChannel
from app.models.campaign_target import CampaignTarget
from app.models.campaign_template import ApprovalStatus, CampaignTemplate, ScenarioType
from app.models.common import Base
from app.models.company import Company
from app.models.company_settings import CompanySettings
from app.models.department import Department
from app.models.document_embedding import DocumentEmbedding
from app.models.employee import ConsentStatus, Employee, EnrollmentStatus
from app.models.identity import (
    LegacyUserMap,
    Membership,
    MembershipRole,
    MembershipStatus,
    PlatformRole,
    PlatformRoleRow,
    ShareGrant,
    User,
    UserStatus,
)
from app.models.learning import (
    Audience,
    BlockKind,
    ContentSource,
    ContentStatus,
    ContentVersion,
    Course,
    CourseProgress,
    Enrollment,
    KnowledgeCheck,
    KnowledgeCheckQuestion,
    LearningCategory,
    LearningEnrollmentStatus,
    LearningPath,
    LearningPathItem,
    LegacyTrainingMap,
    Lesson,
    LessonBlock,
    LessonProgress,
)
from app.models.llm_call_log import LLMCallLog
from app.models.notification import Notification, NotificationType
from app.models.password_reset import PasswordResetToken
from app.models.refresh_session import RefreshSession
from app.models.report_job import ReportJob, ReportJobStatus, ReportType
from app.models.risk import (
    ConfidenceLevel,
    RiskDimension,
    RiskDimensionScore,
    RiskProfile,
    RiskScoreHistory,
    RiskTier,
)
from app.models.scenario import (
    SCENARIO_CATEGORIES,
    SCENARIO_CHANNELS,
    ScenarioDecision,
    ScenarioDefinition,
    ScenarioSession,
    ScenarioSource,
    ScenarioStatus,
)
from app.models.security_event import EventSource, EventType, SecurityEvent
from app.models.template_version import TemplateVersion
from app.models.training import (
    AssignmentStatus,
    ModuleTopic,
    QuestionType,
    TrainingAssignment,
    TrainingAttempt,
    TrainingModule,
    TrainingQuestion,
)
from app.models.twin import (
    TWIN_DIMENSIONS,
    EvidenceKind,
    EvidenceSource,
    TwinEvidence,
    TwinSnapshot,
)
from app.models.url_scan import ScanStatus, SubmittedByType, URLScan, URLVerdict
from app.models.user_account import UserAccount, UserRole

__all__ = [
    "SCENARIO_CATEGORIES",
    "SCENARIO_CHANNELS",
    "TWIN_DIMENSIONS",
    "ApprovalStatus",
    "AssessmentAttempt",
    "AssessmentDefinition",
    "AssessmentResult",
    "AssessmentType",
    "AssignmentStatus",
    "AttemptAnswer",
    "Audience",
    "AuditLog",
    "BankQuestionType",
    "Base",
    "BlockKind",
    "BrowserEnrollment",
    "BrowserSecurityEvent",
    "Campaign",
    "CampaignStatus",
    "CampaignTarget",
    "CampaignTemplate",
    "Company",
    "CompanySettings",
    "ConfidenceLevel",
    "ConsentStatus",
    "ContentSource",
    "ContentStatus",
    "ContentVersion",
    "Course",
    "CourseProgress",
    "DeliveryChannel",
    "Department",
    "DocumentEmbedding",
    "Employee",
    "Enrollment",
    "EnrollmentStatus",
    "EventSource",
    "EventType",
    "EvidenceKind",
    "EvidenceSource",
    "KnowledgeCheck",
    "KnowledgeCheckQuestion",
    "LLMCallLog",
    "LearningCategory",
    "LearningEnrollmentStatus",
    "LearningPath",
    "LearningPathItem",
    "LegacyTrainingMap",
    "LegacyUserMap",
    "Lesson",
    "LessonBlock",
    "LessonProgress",
    "Membership",
    "MembershipRole",
    "MembershipStatus",
    "ModuleTopic",
    "Notification",
    "NotificationType",
    "PasswordResetToken",
    "PlatformRole",
    "PlatformRoleRow",
    "QuestionBank",
    "QuestionForm",
    "QuestionSource",
    "QuestionStatus",
    "QuestionType",
    "ReassessmentSchedule",
    "RefreshSession",
    "ReportJob",
    "ReportJobStatus",
    "ReportType",
    "RiskDimension",
    "RiskDimensionScore",
    "RiskProfile",
    "RiskScoreHistory",
    "RiskTier",
    "ScanStatus",
    "ScenarioDecision",
    "ScenarioDefinition",
    "ScenarioSession",
    "ScenarioSource",
    "ScenarioStatus",
    "ScenarioType",
    "SecurityEvent",
    "ShareGrant",
    "SubmittedByType",
    "TemplateVersion",
    "TrainingAssignment",
    "TrainingAttempt",
    "TrainingModule",
    "TrainingQuestion",
    "TwinEvidence",
    "TwinSnapshot",
    "URLScan",
    "URLVerdict",
    "User",
    "UserAccount",
    "UserRole",
    "UserStatus",
]
