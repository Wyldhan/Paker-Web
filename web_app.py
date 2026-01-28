"""
Web application for Paker - Zazaki POS Tagger
Supports Sorani, Kurmanci, and Zazaki dictionaries.
"""

import asyncio
import logging
from typing import Dict, Optional

from flask import Flask, render_template, request, jsonify, Response

from config import get_config
from models import AnalysisMode, AnalysisRequest
from pos_tagger_improved import ImprovedPOSTagger
from exceptions import ConfigurationError, PakerError

logger = logging.getLogger(__name__)

app = Flask(__name__)

DIALECTS = {
    "sorani": "Sorani",
    "kurmanci": "Kurmanci",
    "zazaki": "Zazaki"
}

_taggers: Dict[str, ImprovedPOSTagger] = {}


def _get_dictionary_paths(dialect: str) -> Optional[Dict[str, str]]:
    config = get_config()
    return config.dialect_dictionaries.get(dialect)


def get_tagger(dialect: str) -> ImprovedPOSTagger:
    if dialect in _taggers:
        return _taggers[dialect]

    paths = _get_dictionary_paths(dialect)
    if not paths:
        raise ConfigurationError(f"Dictionary paths not configured for {dialect}")

    dic_file = paths.get("dic", "").strip()
    aff_file = paths.get("aff", "").strip()
    if not dic_file or not aff_file:
        raise ConfigurationError(f"Dictionary paths missing for {dialect}")

    tagger = ImprovedPOSTagger(dic_file, aff_file)
    _taggers[dialect] = tagger
    return tagger


def run_analysis(text: str, mode: AnalysisMode, dialect: str):
    tagger = get_tagger(dialect)
    request_model = AnalysisRequest(text=text, mode=mode)
    return asyncio.run(tagger.analyze_async(request_model))


def validate_dictionaries() -> Dict[str, str]:
    status = {}
    for dialect in DIALECTS.keys():
        try:
            get_tagger(dialect)
            status[dialect] = "ok"
        except Exception as e:
            status[dialect] = str(e)
    return status


@app.route("/", methods=["GET"])
def index():
    return render_template(
        "index.html",
        dialects=DIALECTS,
        results=None,
        errors=None,
        validation=None,
        selected_dialect="zazaki",
        selected_mode=AnalysisMode.HUNSPELL_FALLBACK.value,
        input_text=""
    )


@app.route("/analyze", methods=["POST"])
def analyze():
    text = request.form.get("text", "").strip()
    dialect = request.form.get("dialect", "zazaki")
    mode_value = request.form.get("mode", AnalysisMode.HUNSPELL_FALLBACK.value)

    errors = []
    results = None

    if not text:
        errors.append("Please enter text to analyze.")

    if dialect not in DIALECTS:
        errors.append("Invalid dialect selected.")

    mode_map = {
        AnalysisMode.HUNSPELL_FALLBACK.value: AnalysisMode.HUNSPELL_FALLBACK,
        AnalysisMode.HUNSPELL_ONLY.value: AnalysisMode.HUNSPELL_ONLY,
        AnalysisMode.LEGACY.value: AnalysisMode.LEGACY
    }
    mode = mode_map.get(mode_value, AnalysisMode.HUNSPELL_FALLBACK)

    if not errors:
        try:
            response = run_analysis(text, mode, dialect)
            results = response.results
        except (ConfigurationError, PakerError) as e:
            errors.append(str(e))
        except Exception as e:
            logger.exception("Unexpected analysis error")
            errors.append(f"Beklenmeyen hata: {e}")

    return render_template(
        "index.html",
        dialects=DIALECTS,
        results=results,
        errors=errors or None,
        validation=None,
        selected_dialect=dialect,
        selected_mode=mode.value,
        input_text=text
    )


@app.route("/validate", methods=["GET"])
def validate():
    validation = validate_dictionaries()
    return render_template(
        "index.html",
        dialects=DIALECTS,
        results=None,
        errors=None,
        validation=validation,
        selected_dialect="zazaki",
        selected_mode=AnalysisMode.HUNSPELL_FALLBACK.value,
        input_text=""
    )


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    payload = request.get_json(silent=True) or {}
    text = (payload.get("text") or "").strip()
    dialect = payload.get("dialect") or "zazaki"
    mode_value = payload.get("mode") or AnalysisMode.HUNSPELL_FALLBACK.value

    if not text:
        return jsonify({"error": "text is required"}), 400
    if dialect not in DIALECTS:
        return jsonify({"error": "invalid dialect"}), 400

    mode_map = {
        AnalysisMode.HUNSPELL_FALLBACK.value: AnalysisMode.HUNSPELL_FALLBACK,
        AnalysisMode.HUNSPELL_ONLY.value: AnalysisMode.HUNSPELL_ONLY,
        AnalysisMode.LEGACY.value: AnalysisMode.LEGACY
    }
    mode = mode_map.get(mode_value, AnalysisMode.HUNSPELL_FALLBACK)

    try:
        response = run_analysis(text, mode, dialect)
        return jsonify({
            "dialect": dialect,
            "mode": mode.value,
            "total_words": response.total_words,
            "processing_time": response.processing_time,
            "cache_hit_rate": response.cache_hit_rate,
            "results": [
                {
                    "word": r.word,
                    "pos_tag": r.pos_tag,
                    "confidence": r.confidence,
                    "analysis": r.analysis
                }
                for r in response.results
            ]
        })
    except (ConfigurationError, PakerError) as e:
        return jsonify({"error": str(e)}), 500
    except Exception as e:
        logger.exception("Unexpected API analysis error")
        return jsonify({"error": f"unexpected error: {e}"}), 500


@app.route("/api/validate", methods=["GET"])
def api_validate():
    return jsonify(validate_dictionaries())


@app.route("/health", methods=["GET"])
def health():
    return {"status": "ok"}


def _results_to_tagged(results):
    parts = []
    for r in results:
        if r.pos_tag == "PUNCT":
            parts.append(r.word)
        else:
            parts.append(f"{r.word}_{r.pos_tag}")
    return " ".join(parts)


def _results_to_conllu(results):
    lines = []
    for idx, r in enumerate(results, 1):
        upos = r.pos_tag if r.pos_tag != "UNK" else "X"
        lines.append(f"{idx}\t{r.word}\t_\t{upos}\t_\t_\t0\t_\t_\t_")
    return "\n".join(lines)


@app.route("/export", methods=["POST"])
def export_results():
    text = request.form.get("text", "").strip()
    dialect = request.form.get("dialect", "zazaki")
    mode_value = request.form.get("mode", AnalysisMode.HUNSPELL_FALLBACK.value)
    export_format = request.form.get("export_format", "tagged")

    if not text:
        return Response("Text is required", status=400)
    if dialect not in DIALECTS:
        return Response("Invalid dialect", status=400)

    mode_map = {
        AnalysisMode.HUNSPELL_FALLBACK.value: AnalysisMode.HUNSPELL_FALLBACK,
        AnalysisMode.HUNSPELL_ONLY.value: AnalysisMode.HUNSPELL_ONLY,
        AnalysisMode.LEGACY.value: AnalysisMode.LEGACY
    }
    mode = mode_map.get(mode_value, AnalysisMode.HUNSPELL_FALLBACK)

    try:
        response = run_analysis(text, mode, dialect)
    except Exception as e:
        return Response(f"Export failed: {e}", status=500)

    if export_format == "tagged":
        content = _results_to_tagged(response.results)
        filename = f"paker_{dialect}.tagged"
        mime = "text/plain"
    elif export_format == "conllu":
        content = _results_to_conllu(response.results)
        filename = f"paker_{dialect}.conllu"
        mime = "text/plain"
    elif export_format == "csv":
        rows = ["word,pos,confidence,analysis"]
        for r in response.results:
            rows.append(f"{r.word},{r.pos_tag},{r.confidence:.2f},{r.analysis.replace(',', ' ')}")
        content = "\n".join(rows)
        filename = f"paker_{dialect}.csv"
        mime = "text/csv"
    elif export_format == "json":
        return api_analyze()
    else:
        return Response("Unsupported export format", status=400)

    return Response(
        content,
        mimetype=mime,
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    app.run(host="0.0.0.0", port=8000, debug=False)

