"""In-process template search (TF-IDF), so no vector database is needed."""
from sklearn.feature_extraction.text import TfidfVectorizer

TEMPLATES = [
    "Structuring, smurfing, cash deposits below reporting threshold: list each deposit with date, amount and reference; explain how close amounts sit to the threshold and how tightly they cluster in time.",
    "Layering, wire transfers, offshore, shell company, multiple jurisdictions: trace the chain of transfers in order, name each hop and jurisdiction, and explain how the route obscures the origin of funds.",
    "Velocity anomaly, rapid micro-transactions, high frequency: compare the observed rate with the customer's baseline and show the busiest period.",
    "Income mismatch, declared income, unexplained wealth: set stated occupation and income against total inbound value and note what evidence of source of funds is missing.",
    "Cryptocurrency, stablecoin, bitcoin wallet, mixer, NFT, darknet: identify conversion points between crypto and fiat, wallets involved and any mixer exposure.",
    "Geographic risk, high-risk jurisdiction, sanctions: identify the countries involved, why they are high risk, and any stated business reason.",
    "General suspicious activity report: identify the subject, describe the activity, give a dated timeline, cite transactions as evidence, and explain the reasonable basis for suspicion.",
]

_vectorizer = TfidfVectorizer(stop_words="english")
_matrix = _vectorizer.fit_transform(TEMPLATES)


def query_templates(text: str, n_results: int = 3) -> list[str]:
    """Best matches first. With no overlap at all, the general template."""
    scores = (_matrix @ _vectorizer.transform([text]).T).toarray().ravel()
    best = [i for i in scores.argsort()[::-1][:n_results] if scores[i] > 0]
    return [TEMPLATES[i] for i in best] or [TEMPLATES[-1]]
