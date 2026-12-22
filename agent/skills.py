"""Skills: what a CV has, what a job asks for, and how well they fit.

Works without any AI: a vocabulary of common skills is matched as whole words in the
CV and in each job description. The fit score is the share of the job's skills the CV covers.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from . import repo, store, userdata

DATA = Path(__file__).resolve().parent.parent / "data"

# canonical name: other spellings
VOCAB: dict[str, list[str]] = {
    # languages
    "Python": ["python"], "Java": ["java"], "JavaScript": ["javascript", "js"], "TypeScript": ["typescript"],
    "Go": ["golang", "go lang"], "Rust": ["rust"], "C++": ["c++", "cpp"], "C#": ["c#", ".net", "dotnet"],
    "C": ["c programming", "embedded c"], "Scala": ["scala"], "Kotlin": ["kotlin"], "Swift": ["swift"],
    "R": ["r programming", "rstudio"], "SQL": ["sql", "postgres", "postgresql", "mysql", "t-sql"], "Bash": ["bash", "shell scripting"],
    "MATLAB": ["matlab"], "PHP": ["php"], "Ruby": ["ruby", "rails"], "Elixir": ["elixir"], "Haskell": ["haskell"],
    "Solidity": ["solidity"], "Julia": ["julia"],
    # web / app
    "React": ["react", "react.js", "reactjs"], "Node.js": ["node.js", "nodejs", "node"], "Next.js": ["next.js", "nextjs"],
    "Vue": ["vue", "vue.js"], "Angular": ["angular"], "Django": ["django"], "Flask": ["flask"], "FastAPI": ["fastapi"],
    "Spring": ["spring boot", "spring"], "GraphQL": ["graphql"], "REST APIs": ["rest api", "restful", "rest apis"],
    "HTML/CSS": ["html", "css"], "iOS": ["ios"], "Android": ["android"], "React Native": ["react native"], "Flutter": ["flutter"],
    # cloud / devops
    "AWS": ["aws", "amazon web services"], "Azure": ["azure"], "GCP": ["gcp", "google cloud"],
    "Docker": ["docker", "containers"], "Kubernetes": ["kubernetes", "k8s"], "Terraform": ["terraform"],
    "Ansible": ["ansible"], "CI/CD": ["ci/cd", "ci cd", "continuous integration", "github actions", "gitlab ci", "jenkins"],
    "Linux": ["linux", "unix"], "Prometheus": ["prometheus"], "Grafana": ["grafana"], "Helm": ["helm"],
    "Networking": ["tcp/ip", "networking", "dns"], "Git": ["git", "github", "gitlab"], "Observability": ["observability", "datadog", "opentelemetry"],
    "Serverless": ["serverless", "lambda"], "Microservices": ["microservices", "microservice"],
    # data
    "Spark": ["spark", "pyspark"], "Kafka": ["kafka"], "Airflow": ["airflow"], "dbt": ["dbt"], "Snowflake": ["snowflake"],
    "Databricks": ["databricks"], "BigQuery": ["bigquery"], "Pandas": ["pandas"], "NumPy": ["numpy"],
    "Tableau": ["tableau"], "Power BI": ["power bi", "powerbi"], "Excel": ["excel"], "ETL": ["etl", "elt", "data pipelines"],
    "Statistics": ["statistics", "statistical", "hypothesis testing", "a/b testing"], "Data visualisation": ["data visualisation", "data visualization"],
    "NoSQL": ["mongodb", "nosql", "dynamodb", "cassandra", "redis"],
    # ML / AI
    "Machine learning": ["machine learning"], "Deep learning": ["deep learning", "neural networks"],
    "PyTorch": ["pytorch", "torch"], "TensorFlow": ["tensorflow", "keras"], "JAX": ["jax"], "scikit-learn": ["scikit-learn", "sklearn"],
    "NLP": ["nlp", "natural language processing"], "Computer vision": ["computer vision", "opencv", "image processing"],
    "LLMs": ["llm", "llms", "large language models", "generative ai", "genai", "rag", "prompt engineering"],
    "Reinforcement learning": ["reinforcement learning"], "MLOps": ["mlops", "model deployment", "mlflow"],
    "Hugging Face": ["hugging face", "huggingface", "transformers"], "CUDA": ["cuda", "gpu programming"],
    # security
    "Security": ["cyber security", "cybersecurity", "information security", "appsec", "penetration testing", "siem", "soc"],
    # product / business / other fields
    "Figma": ["figma"], "UX research": ["user research", "ux research", "usability testing"], "Product management": ["product management", "roadmap"],
    "Agile": ["agile", "scrum", "kanban"], "Jira": ["jira"], "Salesforce": ["salesforce"], "SAP": ["sap"],
    "Financial modelling": ["financial modelling", "financial modeling", "valuation"], "Accounting": ["accounting", "ifrs", "gaap"],
    "CAD": ["cad", "solidworks", "autocad", "catia"], "PLC": ["plc", "scada"], "Lean / Six Sigma": ["lean", "six sigma"],
    "Project management": ["project management", "prince2", "pmp"], "Stakeholder management": ["stakeholder management", "stakeholders"],
    "Communication": ["communication skills", "presentation skills", "written and verbal"],
    "Research": ["research experience", "publications", "peer-reviewed"], "Teaching": ["teaching", "tutoring"],
    "Sales": ["b2b sales", "business development", "lead generation"],
    "Marketing": ["digital marketing", "seo", "content marketing", "google analytics"], "Clinical": ["nmc", "clinical experience", "patient care"],
}


@lru_cache(maxsize=1)
def _patterns() -> list[tuple[str, tuple[str, ...], re.Pattern]]:
    out = []
    for name, spellings in VOCAB.items():
        alt = "|".join(re.escape(s) for s in sorted(spellings, key=len, reverse=True))
        out.append((name, tuple(s.lower() for s in spellings), re.compile(rf"(?<![a-z0-9+#.]){alt}(?![a-z0-9+#])", re.I)))
    return out


def extract(text: str) -> list[str]:
    """Skills mentioned in a CV or a job description, in vocabulary order."""
    return list(_extract((text or "").lower()))


@lru_cache(maxsize=8192)
def _extract(t: str) -> tuple[str, ...]:
    # A plain substring check first (fast); the word-boundary regex only runs when it could match.
    return tuple(name for name, spellings, rx in _patterns() if any(s in t for s in spellings) and rx.search(t))


# ---------------------------------------------------------------- profile
def load_profile() -> dict:
    """The signed-in person's profile (stored in the app database)."""
    got = repo.profile_get()
    return dict(got[0]) if got else {}


def profile_version() -> str | None:
    """Changes whenever the profile is saved; used to cache derived values."""
    got = repo.profile_get()
    return f"{userdata.current()}:{got[1]}" if got else None


def save_profile(p: dict) -> dict:
    uid = userdata.current()
    if not uid:
        raise ValueError("Not signed in")
    cv = str(p.get("cv") or "")[:60000]
    raw = p.get("extra_skills") if isinstance(p.get("extra_skills"), list) else []
    extra = [str(s).strip()[:60] for s in raw[:100] if str(s).strip()]
    visa = p.get("visa") if p.get("visa") in ("student", "graduate", "skilled_worker", "other") else ""
    prof = {
        "name": str(p.get("name") or "").strip()[:80],
        "cv": cv,
        "visa": visa,                           # student | graduate | skilled_worker | other
        "goal": str(p.get("goal") or "").strip()[:300],
        "extra_skills": extra[:50],
        "skills": list(dict.fromkeys(extract(cv) + extra)),
    }
    import time
    repo.profile_put(prof, f"{store.now()}.{time.time_ns() % 10**6}")
    return prof


def fit(profile_skills: list[str], description: str, title: str = "") -> dict | None:
    """{'score': 0-100, 'have': [...], 'missing': [...]} or None when there's nothing to compare."""
    if not profile_skills:
        return None
    wanted = extract(f"{title}\n{description}")
    if len(wanted) < 2:
        return None
    mine = {s.lower() for s in profile_skills}
    have = [s for s in wanted if s.lower() in mine]
    missing = [s for s in wanted if s.lower() not in mine]
    # Skills in the title count double: "Python Developer" needs Python more than a passing mention.
    title_sk = set(extract(title))
    weight = lambda s: 2 if s in title_sk else 1  # noqa: E731
    total = sum(weight(s) for s in wanted)
    score = round(100 * sum(weight(s) for s in have) / total) if total else 0
    return {"score": score, "have": have, "missing": missing[:8]}
