"""Deterministic résumé-to-posting comparison with inspectable evidence."""

from dataclasses import asdict, dataclass
import re

MAX_TEXT = 16_000
SKILLS = {
    "Python": ("python",), "SQL": ("sql", "postgresql", "mysql", "sqlite"),
    "JavaScript": ("javascript", "js"), "TypeScript": ("typescript",),
    "Java": ("java",), "C++": ("c++",), "C#": ("c#", ".net"),
    "React": ("react", "react.js"), "Node.js": ("node.js", "nodejs"),
    "FastAPI": ("fastapi",), "REST APIs": ("rest api", "restful api", "rest apis"),
    "RAG": ("rag", "retrieval augmented generation", "retrieval-augmented generation"),
    "LLMs": ("llm", "llms", "large language model", "large language models"),
    "LangGraph": ("langgraph",), "LangChain": ("langchain",),
    "LLM evaluation": ("llm evaluation", "llm evals", "llm eval", "rag evaluation"),
    "Vector search": ("vector search", "vector database", "vector databases", "pgvector", "pinecone", "faiss"),
    "PyTorch": ("pytorch",), "TensorFlow": ("tensorflow",),
    "scikit-learn": ("scikit-learn", "sklearn"),
    "NLP": ("nlp", "natural language processing"),
    "Document extraction": ("document extraction", "document intelligence", "named entity recognition", "ner"),
    "Docker": ("docker",), "Kubernetes": ("kubernetes", "k8s", "eks", "gke", "aks"),
    "AWS": ("aws", "amazon web services", "sagemaker", "amazon bedrock"),
    "Azure": ("azure",), "GCP": ("gcp", "google cloud", "vertex ai", "bigquery"),
    "Terraform": ("terraform",), "CI/CD": ("ci/cd", "continuous integration"),
    "Git": ("git",), "GitHub Actions": ("github actions",),
    "Spark": ("pyspark", "apache spark", "spark"), "Kafka": ("kafka",),
    "Databricks": ("databricks",), "Snowflake": ("snowflake",),
    "Airflow": ("airflow",), "dbt": ("dbt",),
    "Model monitoring": ("model monitoring", "data drift", "model drift"),
    "OpenTelemetry": ("opentelemetry", "otel"),
    "A/B testing": ("a/b testing", "ab testing"),
    "Excel": ("excel", "microsoft excel"), "Tableau": ("tableau",),
    "Power BI": ("power bi", "powerbi"),
}
NEGATED = re.compile(
    r"\b(?:no|without|lack(?:ing|s)?|not yet|never used)\b|\bnot\s+(?:experienced|familiar|proficient)\b",
    re.I,
)
LEARNING = re.compile(r"\b(?:learning|studying|exploring|coursework|introductory|familiarity)\b", re.I)
DELIVERY = re.compile(
    r"\b(?:built|developed|deployed|designed|implemented|operated|maintained|migrated|automated|tested|evaluated|shipped|trained|optimized|monitored|delivered|created|led|used)\b",
    re.I,
)
REQUIRED = re.compile(r"\b(?:require(?:d|ments?)?|minimum|must(?:[- ]have)?|essential)\b", re.I)
PREFERRED = re.compile(r"\b(?:prefer(?:red|ence)?|nice[- ]to[- ]have|bonus|desirable|optional|a plus)\b", re.I)
NOT_REQUIRED = re.compile(r"\b(?:not required|no.+required|no need for|do not require)\b", re.I)


@dataclass(frozen=True)
class SourceLine:
    number: int
    text: str


@dataclass(frozen=True)
class Requirement:
    key: str
    skill: str
    priority: str
    posting: SourceLine


@dataclass(frozen=True)
class Finding:
    requirement: Requirement
    status: str
    evidence: tuple[SourceLine, ...]
    next_step: str


def line_list(text: str, label: str) -> list[SourceLine]:
    if not text.strip():
        raise ValueError(f"Add {label} to compare.")
    if len(text) > MAX_TEXT:
        raise ValueError(f"Keep {label} under {MAX_TEXT:,} characters.")
    return [
        SourceLine(n, line.strip())
        for n, line in enumerate(text.splitlines(), start=1)
        if line.strip()
    ]


def skill_pattern(aliases: tuple[str, ...]) -> re.Pattern:
    variants = (re.escape(alias).replace(r"\ ", r"\s+") for alias in aliases)
    return re.compile(r"(?<![\w])(?:" + "|".join(variants) + r")(?![\w])", re.I)


PATTERNS = {skill: skill_pattern(aliases) for skill, aliases in SKILLS.items()}
ORDER = {"required": 0, "preferred": 1, "unspecified": 2}
TARGETS = {
    "demonstrated": "Keep this evidence near the top. Make your ownership and outcome easy to verify.",
    "mentioned": "If you have hands-on experience, add one real example with what you did and the outcome.",
    "not_found": "Check whether a real example is missing. If you have none, leave it out.",
}


def get_requirements(lines: list[SourceLine]) -> list[Requirement]:
    section = "unspecified"
    by_skill: dict[str, tuple[str, SourceLine]] = {}
    for line in lines:
        if NOT_REQUIRED.search(line.text):
            continue
        preferred = PREFERRED.search(line.text)
        required = REQUIRED.search(line.text)
        priority = "preferred" if preferred else "required" if required else section
        for skill, pattern in PATTERNS.items():
            if pattern.search(line.text):
                existing = by_skill.get(skill)
                if existing is None or ORDER[priority] < ORDER[existing[0]]:
                    by_skill[skill] = (priority, line)
        wording = line.text.strip(" :#").lower()
        if wording in {"requirements", "required skills", "minimum qualifications", "required qualifications",
                       "preferred qualifications", "preferred skills", "nice to have", "bonus points",
                       "responsibilities", "about us", "benefits", "what you'll do"}:
            section = "preferred" if preferred else "required" if required else "unspecified"
    ordered = sorted(by_skill.items(), key=lambda item: (ORDER[item[1][0]], item[1][1].number, item[0]))
    return [Requirement(f"R{i:02}", skill, priority, line) for i, (skill, (priority, line)) in enumerate(ordered, 1)]


def evidence_strength(match: re.Match, text: str) -> int:
    # Check the neighboring clause, not unrelated clauses on the same line.
    prefix = re.split(r"[;.|]", text[:match.start()])[-1]
    suffix = re.split(r"[;.|]", text[match.end():])[0]
    absence_after = re.match(r"^\s*[:–-]?\s*(?:no|without|zero)\s+(?:hands-on\s+)?(?:experience|exposure)", suffix, re.I)
    if NEGATED.search(prefix[-75:]) or absence_after:
        return 0
    if LEARNING.search(prefix[-50:]):
        return 1
    clause = prefix + match.group() + suffix
    return 2 if DELIVERY.search(clause) else 1


def compare(resume: str, posting: str) -> dict:
    rows = line_list(resume, "a résumé")
    requirements = get_requirements(line_list(posting, "a job posting"))
    findings = []
    for req in requirements:
        ranked = []
        for line in rows:
            strength = max(
                (evidence_strength(match, line.text) for match in PATTERNS[req.skill].finditer(line.text)),
                default=0,
            )
            if strength:
                ranked.append((strength, line))
        ranked.sort(key=lambda item: (-item[0], item[1].number))
        status = "demonstrated" if ranked and ranked[0][0] == 2 else "mentioned" if ranked else "not_found"
        evidence = tuple(line for strength, line in ranked[:2] if strength == ranked[0][0])
        findings.append(Finding(req, status, evidence, TARGETS[status]))
    counts = {status: sum(f.status == status for f in findings) for status in TARGETS}
    return {"counts": counts, "requirements": [asdict(f) for f in findings]}
