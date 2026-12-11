"""AI Smart Triage Engine: Pure-Python TF-IDF + Multinomial Naive Bayes NLP classifier, sentiment, urgency, routing, duplicate & SLA prediction."""

from __future__ import annotations

import json
import math
import random
import re
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import requests
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Complaint, Department, ServiceLevelAgreement, TriageBenchmarkRun

CATEGORY_TO_DEPARTMENT: dict[str, str] = {
    "Examination and Results": "Examination Cell",
    "Attendance": "Academic Department",
    "Fees and Scholarships": "Accounts & Finance",
    "Academics": "Academic Department",
    "Hostel": "Hostel & Mess Administration",
    "Transportation": "Transport Office",
    "Technical Support": "IT Helpdesk",
    "Library": "Central Library",
    "General Issues": "Student Welfare Office",
    "Other": "Student Welfare Office",
}

# Verified labeled training/evaluation dataset for Student Triage & Routing
LABELED_TRIAGE_DATASET: list[tuple[str, str]] = [
    # Examination and Results
    ("My semester exam hall ticket is not downloading from the portal", "Examination and Results"),
    ("I paid my examination fee, but the payment is not showing on the exam portal", "Examination and Results"),
    ("Revaluation marks for Data Structures have not been updated in my grade sheet", "Examination and Results"),
    ("Exam timetable has a clash between two core subjects on Friday", "Examination and Results"),
    ("My supplementary exam result shows absent even though I attended the test", "Examination and Results"),
    ("Need duplicate mark sheet and provisional degree certificate from exam cell", "Examination and Results"),
    ("Internal assessment marks are entered incorrectly in the final transcript", "Examination and Results"),
    ("Unable to register for backlog examinations before tomorrow deadline", "Examination and Results"),
    # Attendance
    ("My attendance is not updated for Computer Networks lab sessions", "Attendance"),
    ("Medical leave attendance condonation has not been approved yet", "Attendance"),
    ("I attended all lectures this week but portal shows absent in Database Systems", "Attendance"),
    ("Biometric attendance machine in Block B did not record my morning punch", "Attendance"),
    ("Attendance percentage dropped below 75 due to missing NCC event OD credit", "Attendance"),
    ("On-duty attendance for hackathon participation is still pending faculty update", "Attendance"),
    ("Wrong absent mark on Monday morning class by substitute lecturer", "Attendance"),
    ("Attendance shortage warning received despite submitting hospitalization documents", "Attendance"),
    # Fees and Scholarships
    ("Tuition fee receipt was not generated after UPI bank deduction", "Fees and Scholarships"),
    ("Post-matric scholarship disbursement is delayed for this academic year", "Fees and Scholarships"),
    ("Double payment charged for semester fee through payment gateway", "Fees and Scholarships"),
    ("Need bonafide fee structure certificate for education bank loan", "Fees and Scholarships"),
    ("Merit scholarship fee waiver has not been adjusted in my semester invoice", "Fees and Scholarships"),
    ("Refund of hostel caution deposit is pending after graduation", "Fees and Scholarships"),
    ("Late fee fine applied even though NEFT transfer was done before due date", "Fees and Scholarships"),
    ("NSP scholarship verification pending at college accounts desk", "Fees and Scholarships"),
    # Academics
    ("Course registration for elective subject Machine Learning is blocked", "Academics"),
    ("Faculty advisor assignment and mentor allocation is missing for our section", "Academics"),
    ("Syllabus copy and lab manual for sixth semester are not uploaded", "Academics"),
    ("Requesting section change due to timetable conflict with minor course", "Academics"),
    ("Project guide allocation for final year capstone has not been announced", "Academics"),
    ("Assignment submission deadline extension request due to server outage", "Academics"),
    ("Classroom projector and whiteboard markers are missing in Room 304", "Academics"),
    ("Academic transcript credit transfer from exchange program needs approval", "Academics"),
    # Hostel
    ("There is no water supply in Boys Hostel Block C since morning", "Hostel"),
    ("Hostel room ceiling fan and electrical socket are sparking dangerously", "Hostel"),
    ("Mess food quality has been poor and unhygienic for the last three days", "Hostel"),
    ("Roommate allocation change request due to severe noise disturbance", "Hostel"),
    ("Hostel bathroom tap is leaking continuously and flooding the corridor", "Hostel"),
    ("Night entry gate pass approval on hostel app is stuck", "Hostel"),
    ("Pest control needed urgently in Girls Hostel second floor rooms", "Hostel"),
    ("Washing machine in hostel laundry area is out of order", "Hostel"),
    # Transportation
    ("College bus route 7 did not stop at Jubilee Hills pickup point today", "Transportation"),
    ("Bus pass renewal QR code is invalid on the shuttle scanner", "Transportation"),
    ("Afternoon college bus is overcrowded and students have to stand", "Transportation"),
    ("Requesting new shuttle stop near Metro Station for evening batch", "Transportation"),
    ("Transport fee receipt mismatch for bus route 12", "Transportation"),
    ("College bus broke down halfway and no backup vehicle arrived", "Transportation"),
    ("Bus driver is driving rashly and skipping scheduled stops", "Transportation"),
    ("GPS live tracking on campus transport app is not updating", "Transportation"),
    # Technical Support
    ("Campus Wi-Fi disconnects every five minutes in the engineering block", "Technical Support"),
    ("Student LMS portal password reset email is not arriving", "Technical Support"),
    ("Computer lab systems in Lab 2 have Python and VS Code crashing", "Technical Support"),
    ("Unable to login to student ERP with official college email ID", "Technical Support"),
    ("Two-factor authentication locked me out of my campus account", "Technical Support"),
    ("College email storage quota is full and blocking incoming exam alerts", "Technical Support"),
    ("Smart classroom audio system is not connecting to HDMI", "Technical Support"),
    ("Eduroam Wi-Fi certificate error on Android and Windows laptops", "Technical Support"),
    # Library
    ("Issued textbook renewal failed on library portal and fine is increasing", "Library"),
    ("IEEE and Springer research paper remote access VPN is not working", "Library"),
    ("Required reference books for Thermodynamics are out of stock in library", "Library"),
    ("Library reading room air conditioning is not cooling properly", "Library"),
    ("Returned book still showing as overdue on my library card", "Library"),
    ("Need overnight issue permission for competitive exam preparation books", "Library"),
    ("Library barcode scanner could not read my new student ID card", "Library"),
    ("Quiet study zone in central library is too noisy during exam week", "Library"),
    # General Issues
    ("Student ID card lost and need replacement procedure", "General Issues"),
    ("Campus drinking water cooler near auditorium needs servicing", "General Issues"),
    ("Anti-ragging cell and student counseling appointment inquiry", "General Issues"),
    ("Parking sticker for two-wheeler inside campus gate", "General Issues"),
    ("Sports complex gymnasium membership registration issue", "General Issues"),
    ("Harassment or bullying concern requiring confidential welfare support", "General Issues"),
    ("Streetlight near main campus walkway is broken at night", "General Issues"),
    ("Canteen hygiene and billing overcharge complaint", "General Issues"),
    # Other
    ("Suggestion for organizing weekend coding club workshop", "Other"),
    ("Alumni mentorship directory access request", "Other"),
    ("General campus event permission inquiry for cultural fest", "Other"),
    ("Miscellaneous administrative feedback regarding notice board", "Other"),
]

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from", "has", "have",
    "i", "in", "is", "it", "my", "not", "of", "on", "or", "our", "the", "this", "to", "was", "with",
}

HIGH_URGENCY_KEYWORDS = {
    "urgent", "immediately", "emergency", "sparking", "fire", "harassment", "ragging",
    "bullying", "unsafe", "safety", "danger", "hospital", "medical", "today", "tomorrow",
    "deadline", "locked out", "blocked", "exam", "hall ticket", "payment", "deducted",
    "double payment", "failed", "not showing", "no water", "electricity", "critical",
    "threat", "distressed", "anxious", "help me", "severe",
}

MEDIUM_URGENCY_KEYWORDS = {
    "not updated", "delayed", "pending", "broken", "not working", "disconnected",
    "error", "issue", "problem", "missing", "incorrect", "wrong", "late", "shortage",
    "overcrowded", "leaking", "clash",
}

FRUSTRATED_WORDS = {
    "frustrated", "angry", "ridiculous", "unacceptable", "worst", "terrible", "pathetic",
    "again", "multiple times", "nobody", "ignored", "useless", "fed up", "horrible",
    "still pending", "since weeks", "no response", "disappointed",
}

DISTRESSED_WORDS = {
    "harassment", "ragging", "bully", "bullying", "threat", "unsafe", "scared",
    "panic", "depressed", "mental", "crisis", "emergency", "helpless", "desperate",
    "hospital", "danger", "sparking", "injury", "assault",
}


def _tokenize(text: str) -> list[str]:
    words = [w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if w not in STOPWORDS and len(w) > 1]
    bigrams = [f"{words[i]}_{words[i + 1]}" for i in range(len(words) - 1)]
    return words + bigrams


class TfidfNaiveBayesClassifier:
    """Pure-Python TF-IDF weighted Multinomial Naive Bayes classifier with softmax probabilities."""

    def __init__(self, alpha: float = 0.35) -> None:
        self.alpha = alpha
        self.classes: list[str] = []
        self.class_priors: dict[str, float] = {}
        self.idf: dict[str, float] = {}
        self.token_log_probs: dict[str, dict[str, float]] = {}
        self.default_log_probs: dict[str, float] = {}
        self.vocab: set[str] = set()

    def fit(self, texts: list[str], labels: list[str]) -> None:
        n_docs = len(texts)
        doc_tokens = [_tokenize(t) for t in texts]
        df: Counter[str] = Counter()
        for toks in doc_tokens:
            df.update(set(toks))

        self.vocab = set(df.keys())
        self.idf = {tok: math.log((1.0 + n_docs) / (1.0 + cnt)) + 1.0 for tok, cnt in df.items()}

        class_counts = Counter(labels)
        self.classes = sorted(class_counts.keys())
        self.class_priors = {c: math.log(class_counts[c] / n_docs) for c in self.classes}

        class_tfidf_sums: dict[str, Counter[str]] = {c: Counter() for c in self.classes}
        class_total_weights: dict[str, float] = {c: 0.0 for c in self.classes}

        for toks, lbl in zip(doc_tokens, labels):
            tf = Counter(toks)
            total_len = max(1, len(toks))
            for tok, cnt in tf.items():
                weight = (cnt / total_len) * self.idf.get(tok, 1.0)
                class_tfidf_sums[lbl][tok] += weight
                class_total_weights[lbl] += weight

        v_size = max(1, len(self.vocab))
        for c in self.classes:
            denom = class_total_weights[c] + self.alpha * v_size
            self.default_log_probs[c] = math.log(self.alpha / denom)
            self.token_log_probs[c] = {
                tok: math.log((class_tfidf_sums[c][tok] + self.alpha) / denom)
                for tok in self.vocab
            }

    def predict_proba(self, text: str) -> dict[str, float]:
        toks = _tokenize(text)
        scores: dict[str, float] = {}
        for c in self.classes:
            s = self.class_priors[c]
            lp_map = self.token_log_probs[c]
            def_lp = self.default_log_probs[c]
            for tok in toks:
                if tok in self.vocab:
                    s += lp_map.get(tok, def_lp) * self.idf.get(tok, 1.0)
            scores[c] = s

        max_s = max(scores.values())
        exp_scores = {c: math.exp(v - max_s) for c, v in scores.items()}
        total = sum(exp_scores.values()) or 1.0
        return {c: v / total for c, v in exp_scores.items()}

    def predict(self, text: str) -> tuple[str, float]:
        probs = self.predict_proba(text)
        best_cls = max(probs.items(), key=lambda x: x[1])
        return best_cls[0], float(best_cls[1])


_ACTIVE_DUPLICATE_STATUSES = {"Submitted", "Assigned", "In Progress", "Escalated"}

_PHRASE_REPLACEMENTS = (
    ("hall ticket", "hallticket"),
    ("admit card", "hallticket"),
    ("wi-fi", "wifi"),
    ("wi fi", "wifi"),
    ("mark sheet", "marksheet"),
    ("score card", "marksheet"),
    ("id card", "idcard"),
    ("not showing", "missing"),
    ("not reflected", "missing"),
    ("not updated", "unupdated"),
    ("not working", "broken"),
)

_SYNONYM_MAP = {
    "exam": "exam", "exams": "exam", "examination": "exam", "examinations": "exam",
    "fee": "fee", "fees": "fee", "tuition": "fee", "dues": "fee",
    "pay": "pay", "paid": "pay", "paying": "pay", "payment": "pay", "payments": "pay",
    "receipt": "receipt", "receipts": "receipt", "challan": "receipt", "invoice": "receipt", "transaction": "receipt",
    "show": "show", "shows": "show", "showing": "show", "shown": "show", "visible": "show",
    "reflect": "show", "reflected": "show", "reflecting": "show", "appear": "show", "appeared": "show",
    "update": "update", "updates": "update", "updated": "update", "updating": "update",
    "missing": "missing", "unupdated": "missing", "absent": "missing", "uncredited": "missing", "pending": "missing",
    "wifi": "wifi", "internet": "wifi", "network": "wifi", "broadband": "wifi", "hotspot": "wifi",
    "disconnect": "disconnect", "disconnected": "disconnect", "disconnecting": "disconnect",
    "drop": "disconnect", "drops": "disconnect", "dropping": "disconnect", "unstable": "disconnect", "outage": "disconnect",
    "attendance": "attendance", "attended": "attendance", "present": "attendance",
    "marks": "marks", "mark": "marks", "score": "marks", "scores": "marks", "grade": "marks", "grades": "marks", "result": "marks", "results": "marks", "marksheet": "marks",
    "hostel": "hostel", "dorm": "hostel", "dormitory": "hostel",
    "room": "room", "rooms": "room",
    "leak": "leak", "leaks": "leak", "leaking": "leak", "leakage": "leak", "dripping": "leak",
    "broken": "broken", "damaged": "broken", "faulty": "broken", "malfunction": "broken",
    "issue": "issue", "issues": "issue", "problem": "issue", "problems": "issue", "error": "issue", "errors": "issue", "fail": "issue", "failed": "issue", "failing": "issue",
    "unable": "unable", "cannot": "unable", "cant": "unable",
    "bus": "transport", "shuttle": "transport", "transport": "transport", "transportation": "transport",
    "delay": "delay", "delayed": "delay", "delays": "delay", "late": "delay",
    "scholarship": "scholarship", "scholarships": "scholarship", "stipend": "scholarship",
    "credit": "credit", "credited": "credit", "disburse": "credit", "disbursed": "credit", "disbursement": "credit", "released": "credit",
    "reval": "reval", "revaluation": "reval", "recheck": "reval", "rechecking": "reval", "recounting": "reval",
    "certificate": "certificate", "certificates": "certificate", "transcript": "certificate", "transcripts": "certificate",
    "portal": "portal", "website": "portal", "site": "portal", "erp": "portal", "lms": "portal", "system": "portal",
    "login": "login", "signin": "login", "logged": "login",
    "locked": "locked", "blocked": "locked", "suspended": "locked", "denied": "locked", "disabled": "locked",
    "library": "library", "book": "library", "books": "library",
}


_DUP_EXTRA_STOPWORDS = {
    "student", "students", "college", "campus", "yesterday", "today",
    "still", "since", "days", "day", "week", "weeks", "very", "even",
    "already", "trying", "tried", "please", "kindly", "help", "request",
}


def _normalize_dup_token(token: str) -> str:
    if token in _SYNONYM_MAP:
        return _SYNONYM_MAP[token]
    stemmed = token
    if len(token) > 5 and token.endswith("ing"):
        stemmed = token[:-3]
    elif len(token) > 4 and token.endswith("ed"):
        stemmed = token[:-2]
    elif len(token) > 4 and token.endswith("es"):
        stemmed = token[:-2]
    elif len(token) > 4 and token.endswith("s"):
        stemmed = token[:-1]
    return _SYNONYM_MAP.get(stemmed, stemmed)


def _semantic_tokens(text: str) -> tuple[list[str], list[str]]:
    low = (text or "").lower()
    for src, dst in _PHRASE_REPLACEMENTS:
        low = low.replace(src, f" {dst} ")
    raw_words = re.findall(r"[a-z0-9]+", low)
    words = [
        _normalize_dup_token(w)
        for w in raw_words
        if w not in STOPWORDS and w not in _DUP_EXTRA_STOPWORDS and len(w) > 1
    ]
    bigrams = [f"{words[i]}_{words[i + 1]}" for i in range(len(words) - 1)]
    return words, bigrams


def _tfidf_cosine_similarity(text_a: str, text_b: str) -> float:
    toks_a = _tokenize(text_a)
    toks_b = _tokenize(text_b)
    if not toks_a or not toks_b:
        return 0.0
    ca, cb = Counter(toks_a), Counter(toks_b)
    common = set(ca.keys()) & set(cb.keys())
    dot = sum(ca[k] * cb[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in ca.values()))
    norm_b = math.sqrt(sum(v * v for v in cb.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _cosine_weighted(ca: Counter[str], cb: Counter[str], idf: dict[str, float]) -> float:
    if not ca or not cb:
        return 0.0
    va = {t: cnt * idf.get(t, 1.0) for t, cnt in ca.items()}
    vb = {t: cnt * idf.get(t, 1.0) for t, cnt in cb.items()}
    na = math.sqrt(sum(v * v for v in va.values()))
    nb = math.sqrt(sum(v * v for v in vb.values()))
    if na == 0.0 or nb == 0.0:
        return 0.0
    common = set(va.keys()) & set(vb.keys())
    return sum(va[t] * vb[t] for t in common) / (na * nb)


def _corpus_duplicate_similarities(query_text: str, candidate_texts: list[str]) -> list[float]:
    """Compute semantic unigram/bigram cosine + Jaccard similarity without downweighting small-history matches."""
    q_uni, q_bi = _semantic_tokens(query_text)
    if not q_uni or not candidate_texts:
        return [0.0 for _ in candidate_texts]

    cand_parsed = [_semantic_tokens(txt) for txt in candidate_texts]
    # Only apply corpus IDF when comparing against >= 4 historical tickets so small student histories don't penalize shared terms.
    if len(candidate_texts) >= 4:
        df: Counter[str] = Counter()
        all_unis = [q_uni] + [u for u, _ in cand_parsed]
        for doc in all_unis:
            for t in set(doc):
                df[t] += 1
        n_docs = len(all_unis)
        idf = {t: math.log((1.0 + n_docs) / (1.0 + freq)) + 1.0 for t, freq in df.items()}
    else:
        idf = {}

    q_uni_tf = Counter(q_uni)
    q_bi_tf = Counter(q_bi)
    q_uni_set = set(q_uni)

    scores: list[float] = []
    for c_uni, c_bi in cand_parsed:
        if not c_uni:
            scores.append(0.0)
            continue
        uni_cos = _cosine_weighted(q_uni_tf, Counter(c_uni), idf)
        bi_cos = _cosine_weighted(q_bi_tf, Counter(c_bi), {}) if (q_bi and c_bi) else 0.0
        c_uni_set = set(c_uni)
        union_len = len(q_uni_set | c_uni_set)
        jacc = (len(q_uni_set & c_uni_set) / union_len) if union_len else 0.0
        blended = min(1.0, (0.62 * uni_cos) + (0.16 * bi_cos) + (0.22 * jacc))
        scores.append(blended)
    return scores


class AITriageEngine:
    """Trains and serves the TF-IDF + Multinomial Naive Bayes classifier and rule-based safeguards."""

    def __init__(self) -> None:
        self.model_name = "EduMate-TFIDF-NaiveBayes-v1"
        self.classifier = TfidfNaiveBayesClassifier(alpha=0.25)
        self.benchmark_metrics: dict[str, Any] = {}
        self._train_and_benchmark()

    def _train_and_benchmark(self) -> None:
        by_class: dict[str, list[str]] = defaultdict(list)
        for text, label in LABELED_TRIAGE_DATASET:
            by_class[label].append(text)

        rng = random.Random(42)
        X_train, y_train, X_test, y_test = [], [], [], []
        for label, samples in sorted(by_class.items()):
            shuffled = list(samples)
            rng.shuffle(shuffled)
            n_test = max(1, round(len(shuffled) * 0.25))
            for t in shuffled[:n_test]:
                X_test.append(t)
                y_test.append(label)
            for t in shuffled[n_test:]:
                X_train.append(t)
                y_train.append(label)

        eval_clf = TfidfNaiveBayesClassifier(alpha=0.25)
        eval_clf.fit(X_train, y_train)

        t0 = time.perf_counter()
        y_pred = [eval_clf.predict(t)[0] for t in X_test]
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        correct = sum(1 for a, b in zip(y_test, y_pred) if a == b)
        acc = (correct / max(1, len(y_test))) * 100.0

        # Macro-F1 across all classes in y_test
        f1s = []
        for cls in sorted(set(y_test)):
            tp = sum(1 for yt, yp in zip(y_test, y_pred) if yt == cls and yp == cls)
            fp = sum(1 for yt, yp in zip(y_test, y_pred) if yt != cls and yp == cls)
            fn = sum(1 for yt, yp in zip(y_test, y_pred) if yt == cls and yp != cls)
            prec = tp / (tp + fp) if (tp + fp) else 0.0
            rec = tp / (tp + fn) if (tp + fn) else 0.0
            f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
            f1s.append(f1)
        macro_f1 = (sum(f1s) / max(1, len(f1s))) * 100.0

        self.benchmark_metrics = {
            "model_name": self.model_name,
            "total_test_samples": len(y_test),
            "correct_predictions": correct,
            "accuracy_pct": round(acc, 2),
            "macro_f1": round(macro_f1, 2),
            "avg_latency_ms": round(elapsed_ms / max(len(y_test), 1), 3),
        }

        # Fit production classifier on full verified corpus
        self.classifier.fit([t for t, _ in LABELED_TRIAGE_DATASET], [c for _, c in LABELED_TRIAGE_DATASET])

    def _rule_boost_category(self, text_lower: str, ml_category: str, ml_conf: float) -> tuple[str, float, str]:
        """Apply explicit domain rules when strong compound signals appear (e.g., exam + fee)."""
        has_exam = any(k in text_lower for k in ("exam", "examination", "hall ticket", "mark sheet", "revaluation", "grade"))
        has_fee = any(k in text_lower for k in ("fee", "payment", "paid", "receipt", "scholarship", "refund", "tuition"))
        has_attendance = any(k in text_lower for k in ("attendance", "absent", "condonation", "biometric"))
        has_hostel = any(k in text_lower for k in ("hostel", "mess", "dorm", "roommate", "warden"))
        has_transport = any(k in text_lower for k in ("bus", "shuttle", "transport", "route"))
        has_tech = any(k in text_lower for k in ("wifi", "wi-fi", "portal", "login", "password", "erp", "lms", "server"))
        has_library = any(k in text_lower for k in ("library", "book", "books", "journal", "ieee"))

        if has_exam and has_fee:
            return "Examination and Results", max(ml_conf, 0.94), "Exam fee payment issue matched Examination Cell routing rule."
        if has_attendance and not has_exam:
            return "Attendance", max(ml_conf, 0.91), "Attendance keyword matched Academic Department attendance workflow."
        if has_fee and not has_exam:
            return "Fees and Scholarships", max(ml_conf, 0.90), "Fee/scholarship keyword matched Accounts & Finance workflow."
        if has_hostel:
            return "Hostel", max(ml_conf, 0.90), "Hostel/mess keyword matched Hostel & Mess Administration."
        if has_transport:
            return "Transportation", max(ml_conf, 0.90), "Bus/transport keyword matched Transport Office."
        if has_tech:
            return "Technical Support", max(ml_conf, 0.89), "IT/Portal/Wi-Fi keyword matched IT Helpdesk."
        if has_library:
            return "Library", max(ml_conf, 0.90), "Library keyword matched Central Library."
        return ml_category, ml_conf, "Classified using TF-IDF + Multinomial Naive Bayes NLP model."

    def analyze_sentiment_and_urgency(self, text: str, category: str) -> dict[str, Any]:
        """Detect sentiment, distress/frustration flags, urgency score, and recommended priority."""
        low = text.lower()
        distress_hits = [w for w in DISTRESSED_WORDS if w in low]
        frustration_hits = [w for w in FRUSTRATED_WORDS if w in low]
        high_hits = [w for w in HIGH_URGENCY_KEYWORDS if w in low]
        med_hits = [w for w in MEDIUM_URGENCY_KEYWORDS if w in low]

        score = 0.25
        score += min(0.45, 0.18 * len(high_hits))
        score += min(0.20, 0.08 * len(med_hits))
        score += min(0.30, 0.20 * len(distress_hits))
        score += min(0.15, 0.08 * len(frustration_hits))
        if "!" in text:
            score += 0.05
        if category in ("Examination and Results", "Fees and Scholarships") and any(
            k in low for k in ("paid", "payment", "hall ticket", "deadline", "tomorrow", "not showing")
        ):
            score = max(score, 0.78)
        score = round(min(0.99, score), 3)

        if distress_hits:
            sentiment = "Distressed"
        elif frustration_hits:
            sentiment = "Frustrated"
        elif any(w in low for w in ("please", "thank", "kindly", "request")):
            sentiment = "Neutral"
        else:
            sentiment = "Concerned" if score >= 0.45 else "Neutral"

        if score >= 0.70 or distress_hits:
            priority = "High"
            urgency_level = "Critical" if distress_hits or score >= 0.85 else "High"
        elif score >= 0.42:
            priority = "Medium"
            urgency_level = "Medium"
        else:
            priority = "Low"
            urgency_level = "Low"

        flagged_human = bool(distress_hits or (sentiment == "Frustrated" and score >= 0.75))

        return {
            "sentiment": sentiment,
            "urgency_level": urgency_level,
            "urgency_score": score,
            "priority": priority,
            "is_flagged_human_review": flagged_human,
            "signals": high_hits[:4] + distress_hits[:3] + frustration_hits[:3],
        }

    def find_duplicate_candidates(
        self,
        text: str,
        db: Session,
        category: Optional[str] = None,
        department_id: Optional[int] = None,
        viewer_user_id: Optional[int] = None,
        viewer_role: str = "student",
        exclude_ticket_id: Optional[str] = None,
        limit: int = 3,
        threshold: float = 0.45,
    ) -> list[dict[str, Any]]:
        """Find possible duplicate complaints using semantic text similarity and metadata while enforcing role privacy."""
        query = db.query(Complaint)
        if viewer_role == "student":
            # Enforce student privacy: only compare against complaints this student owns.
            if viewer_user_id is None:
                return []
            query = query.filter(Complaint.student_id == viewer_user_id)
        elif viewer_role == "staff" and department_id is not None:
            query = query.filter(Complaint.department_id == department_id)

        if exclude_ticket_id:
            query = query.filter(Complaint.ticket_id != exclude_ticket_id)

        existing = query.order_by(Complaint.created_at.desc()).limit(200).all()
        if not existing:
            return []

        cand_texts = [f"{c.title} {c.translated_description_en or c.description}" for c in existing]
        raw_scores = _corpus_duplicate_similarities(text, cand_texts)
        dept_names = {d.id: d.name for d in db.query(Department).all()}

        check_category = category if (category and category != "Auto") else None
        candidates: list[dict[str, Any]] = []
        for c, raw_sim in zip(existing, raw_scores):
            if raw_sim < 0.20:
                continue
            adjusted = raw_sim
            same_category = bool(check_category and c.category == check_category)
            same_department = bool(department_id and c.department_id == department_id)
            diff_category = bool(check_category and c.category and c.category != check_category)
            if same_category:
                adjusted += 0.08
            elif diff_category:
                # Penalize cross-category matches so complaints across distinct categories require near-exact overlap.
                adjusted -= 0.25
            if same_department:
                adjusted += 0.05

            effective_score = max(0.0, min(1.0, adjusted))
            is_active = c.status in _ACTIVE_DUPLICATE_STATUSES
            # Active same-category complaints use threshold; resolved/closed or cross-category require stronger overlap.
            required = threshold if is_active else max(threshold, 0.72)
            if diff_category:
                required = max(required, 0.68)
            if effective_score < required or raw_sim < 0.30:
                continue

            desc_preview = (c.description or c.translated_description_en or "").strip()
            if len(desc_preview) > 220:
                desc_preview = desc_preview[:217].rstrip() + "..."
            candidates.append(
                {
                    "ticket_id": c.ticket_id,
                    "title": c.title,
                    "description": desc_preview,
                    "category": c.category,
                    "department": dept_names.get(c.department_id, "General Support"),
                    "department_id": c.department_id,
                    "priority": c.priority,
                    "status": c.status,
                    "similarity_score": round(effective_score, 3),
                    "raw_similarity": round(raw_sim, 3),
                    "same_category": same_category,
                    "is_active": is_active,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                }
            )

        candidates.sort(key=lambda item: (1 if item["is_active"] else 0, item["similarity_score"]), reverse=True)
        return candidates[:max(1, limit)]

    def detect_duplicate(
        self,
        text: str,
        db: Session,
        exclude_ticket_id: str | None = None,
        category: Optional[str] = None,
        department_id: Optional[int] = None,
        viewer_user_id: Optional[int] = None,
        viewer_role: str = "student",
    ) -> tuple[Optional[str], Optional[float]]:
        """Return the top duplicate ticket ID and similarity score within the viewer's authorized scope."""
        candidates = self.find_duplicate_candidates(
            text=text,
            db=db,
            category=category,
            department_id=department_id,
            viewer_user_id=viewer_user_id,
            viewer_role=viewer_role,
            exclude_ticket_id=exclude_ticket_id,
            limit=1,
        )
        if candidates:
            return candidates[0]["ticket_id"], candidates[0]["similarity_score"]
        return None, None

    def _try_external_llm(self, text: str) -> Optional[dict[str, Any]]:
        """Optional Gemini API triage enhancement if GEMINI_API_KEY is configured."""
        if not settings.GEMINI_API_KEY:
            return None
        categories = ", ".join(CATEGORY_TO_DEPARTMENT.keys())
        prompt = (
            "Classify this university student support complaint into JSON with keys: "
            f"category (one of: {categories}), priority (High|Medium|Low), sentiment (Neutral|Concerned|Frustrated|Distressed), reason. "
            f"Complaint: {text}"
        )
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={settings.GEMINI_API_KEY}"
            resp = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=6,
            )
            if resp.status_code == 200:
                raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                match = re.search(r"\{.*\}", raw, re.DOTALL)
                if match:
                    parsed = json.loads(match.group(0))
                    if parsed.get("category") in CATEGORY_TO_DEPARTMENT:
                        return parsed
        except Exception:
            return None
        return None

    def predict_resolution_deadline(
        self,
        db: Session,
        category: str,
        priority: str,
        department: Optional[Department],
    ) -> tuple[datetime, datetime]:
        """Compute expected resolution ETA and hard SLA deadline from SLA table + historical resolution times."""
        now = datetime.now(timezone.utc)
        sla = (
            db.query(ServiceLevelAgreement)
            .filter(ServiceLevelAgreement.priority == priority, ServiceLevelAgreement.is_active.is_(True))
            .first()
        )
        base_hours = sla.resolution_hours if sla else (12 if priority == "High" else 48 if priority == "Medium" else 72)
        if department and department.default_sla_hours:
            sla_hours = min(base_hours, department.default_sla_hours) if priority == "High" else department.default_sla_hours
        else:
            sla_hours = base_hours

        resolved = (
            db.query(Complaint)
            .filter(Complaint.category == category, Complaint.resolved_at.isnot(None))
            .limit(30)
            .all()
        )
        if resolved:
            durations = []
            for r in resolved:
                if r.resolved_at and r.created_at:
                    c_at = r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc)
                    r_at = r.resolved_at if r.resolved_at.tzinfo else r.resolved_at.replace(tzinfo=timezone.utc)
                    durations.append(max(1.0, (r_at - c_at).total_seconds() / 3600.0))
            if durations:
                hist_avg = sum(durations) / len(durations)
                predicted_hours = round(0.6 * sla_hours + 0.4 * hist_avg, 1)
            else:
                predicted_hours = float(sla_hours)
        else:
            predicted_hours = float(sla_hours * 0.8)

        expected_at = now + timedelta(hours=predicted_hours)
        sla_deadline_at = now + timedelta(hours=sla_hours)
        return expected_at, sla_deadline_at

    def triage(
        self,
        title: str,
        description_en: str,
        db: Session,
        requested_category: Optional[str] = None,
        requested_priority: Optional[str] = None,
        student_id: Optional[int] = None,
        viewer_role: str = "student",
        requested_department_id: Optional[int] = None,
    ) -> dict[str, Any]:
        """Run full AI triage pipeline: category, priority, department, sentiment, urgency, duplicates, SLA."""
        t0 = time.perf_counter()
        combined_text = f"{title}. {description_en}".strip()

        ml_category, ml_conf = self.classifier.predict(combined_text)
        category, conf, explanation = self._rule_boost_category(combined_text.lower(), ml_category, ml_conf)
        model_used = self.model_name

        llm_res = self._try_external_llm(combined_text)
        if llm_res:
            category = llm_res["category"]
            model_used = "Gemini-2.0-Flash+EduMateRules"
            explanation = llm_res.get("reason", explanation)
            conf = max(conf, 0.92)

        final_category = requested_category if (requested_category and requested_category in CATEGORY_TO_DEPARTMENT and requested_category != "Auto") else category
        department_name = CATEGORY_TO_DEPARTMENT.get(final_category, "Student Welfare Office")

        sentiment_info = self.analyze_sentiment_and_urgency(combined_text, final_category)
        final_priority = requested_priority if requested_priority in ("High", "Medium", "Low") else sentiment_info["priority"]

        dept_obj = (
            db.query(Department).filter(Department.id == requested_department_id).first()
            if requested_department_id
            else None
        )
        if not dept_obj:
            dept_obj = db.query(Department).filter(Department.name == department_name).first()
        else:
            department_name = dept_obj.name

        dup_candidates = self.find_duplicate_candidates(
            text=combined_text,
            db=db,
            category=final_category,
            department_id=dept_obj.id if dept_obj else None,
            viewer_user_id=student_id,
            viewer_role=viewer_role,
        )
        dup_ticket_id = dup_candidates[0]["ticket_id"] if dup_candidates else None
        dup_score = dup_candidates[0]["similarity_score"] if dup_candidates else None

        expected_at, sla_deadline_at = self.predict_resolution_deadline(db, final_category, final_priority, dept_obj)

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        return {
            "model_used": model_used,
            "predicted_category": category,
            "final_category": final_category,
            "predicted_priority": sentiment_info["priority"],
            "final_priority": final_priority,
            "predicted_department": department_name,
            "department_id": dept_obj.id if dept_obj else None,
            "assignment_group": dept_obj.assignment_group if dept_obj else "SN-Student-Welfare",
            "confidence_score": round(conf, 3),
            "sentiment": sentiment_info["sentiment"],
            "urgency_level": sentiment_info["urgency_level"],
            "urgency_score": sentiment_info["urgency_score"],
            "is_flagged_human_review": sentiment_info["is_flagged_human_review"],
            "duplicate_ticket_id": dup_ticket_id,
            "duplicate_score": dup_score,
            "duplicate_candidates": dup_candidates,
            "expected_resolution_at": expected_at,
            "sla_deadline_at": sla_deadline_at,
            "classification_time_ms": elapsed_ms,
            "explanation": explanation,
        }


triage_engine = AITriageEngine()


def sync_benchmark_to_db(db: Session) -> TriageBenchmarkRun:
    """Persist the verified holdout evaluation run into the database."""
    m = triage_engine.benchmark_metrics
    existing = (
        db.query(TriageBenchmarkRun)
        .filter(TriageBenchmarkRun.model_name == m["model_name"])
        .order_by(TriageBenchmarkRun.evaluated_at.desc())
        .first()
    )
    if existing:
        return existing
    run = TriageBenchmarkRun(
        model_name=m["model_name"],
        total_test_samples=m["total_test_samples"],
        correct_predictions=m["correct_predictions"],
        accuracy_pct=m["accuracy_pct"],
        macro_f1=m["macro_f1"],
        avg_latency_ms=m["avg_latency_ms"],
    )
    db.add(run)
    db.flush()
    return run
