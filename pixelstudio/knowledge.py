"""Biblioteca autorizada, preferências e memória de trabalho em SQLite."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4
import json
import sqlite3

import numpy as np
from PIL import Image

from . import analysis
from .document import matrix
from .imaging import json_file, png_bytes

SCHEMA = """
CREATE TABLE IF NOT EXISTS sprite (
 id TEXT PRIMARY KEY, digest TEXT NOT NULL UNIQUE, name TEXT NOT NULL, category TEXT NOT NULL,
 source TEXT NOT NULL, license TEXT NOT NULL, png BLOB NOT NULL, descriptor TEXT NOT NULL,
 analysis TEXT NOT NULL, analysis_version TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS sprite_category ON sprite(category);
CREATE TABLE IF NOT EXISTS analysis_history (
 sprite_id TEXT NOT NULL REFERENCES sprite(id), version TEXT NOT NULL, report TEXT NOT NULL,
 PRIMARY KEY(sprite_id, version)
);
CREATE TABLE IF NOT EXISTS style (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, references_json TEXT NOT NULL,
 profile TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS preference (
 id INTEGER PRIMARY KEY, profile TEXT NOT NULL, left_id TEXT, right_id TEXT,
 decision TEXT NOT NULL, context TEXT NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS preference_profile ON preference(profile);
CREATE TABLE IF NOT EXISTS session (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, state TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS event (
 id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES session(id), type TEXT NOT NULL,
 payload TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS experiment (
 id TEXT PRIMARY KEY, status TEXT NOT NULL, config TEXT NOT NULL, report TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS candidate (
 experiment TEXT NOT NULL REFERENCES experiment(id), id TEXT NOT NULL, png BLOB NOT NULL,
 details TEXT NOT NULL, PRIMARY KEY(experiment, id)
);
"""


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def digest(pixels):
    return sha256(f"{pixels.shape}".encode() + pixels.tobytes()).hexdigest()


def from_png(data):
    with Image.open(BytesIO(data)) as image:
        return np.array(image.convert("RGBA"))


class Knowledge:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=12)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def import_reference(self, pixels, name, category, source, license):
        if any(not isinstance(text, str) or not text.strip() for text in (name, category, source, license)):
            raise ValueError("Identifique nome, categoria, origem e licença/autorização")
        pixels = matrix(pixels)
        fingerprint = digest(pixels)
        report = analysis.analyze(pixels)
        values = (uuid4().hex, fingerprint, name.strip(), category.strip().lower(), source.strip(), license.strip(),
                  png_bytes(pixels), dump(analysis.descriptor(pixels).tolist()), dump(report), analysis.VERSION, utc())
        with self.connect() as db:
            cursor = db.execute("INSERT OR IGNORE INTO sprite VALUES(?,?,?,?,?,?,?,?,?,?,?)", values)
            inserted = cursor.rowcount == 1
            row = db.execute("SELECT id,name FROM sprite WHERE digest=?", (fingerprint,)).fetchone()
            if inserted:
                db.execute("INSERT INTO analysis_history VALUES(?,?,?)", (row["id"], analysis.VERSION, dump(report)))
        return {"id": row["id"], "name": row["name"], "duplicate": not inserted, "digest": fingerprint}

    def reference(self, identifier):
        with self.connect() as db:
            row = db.execute("SELECT * FROM sprite WHERE id=?", (identifier,)).fetchone()
        if not row:
            raise ValueError("Referência não encontrada")
        data = dict(row)
        pixels = from_png(data.pop("png"))
        if digest(pixels) != data["digest"]:
            raise ValueError("A imagem da biblioteca falhou na verificação de integridade")
        data["analysis"] = json.loads(data["analysis"])
        data.pop("descriptor")
        return data, pixels

    def reanalyze(self, identifier):
        _, pixels = self.reference(identifier)
        report = analysis.analyze(pixels)
        with self.connect() as db:
            db.execute("UPDATE sprite SET analysis=?,descriptor=?,analysis_version=? WHERE id=?",
                       (dump(report), dump(analysis.descriptor(pixels).tolist()), analysis.VERSION, identifier))
            db.execute("INSERT OR REPLACE INTO analysis_history VALUES(?,?,?)", (identifier, analysis.VERSION, dump(report)))
        return report

    def find(self, pixels=None, category="", query="", lighting="", material="", max_colors=None,
             dark_outline=None, limit=30, preference_profile=""):
        if type(limit) is not int or not 1 <= limit <= 250:
            raise ValueError("Limite da busca inválido")
        target = analysis.descriptor(pixels) if pixels is not None else None
        preference = {}
        if preference_profile:
            for entry in reversed(self.preferences(preference_profile, 250)):
                left, right = entry["left_id"], entry["right_id"]
                decision = entry["decision"]
                if decision in ("left", "right"):
                    favored, other = (left, right) if decision == "left" else (right, left)
                    preference[favored] = .25
                    preference[other] = -.25
                elif left and decision in ("approve", "reject"):
                    preference[left] = .35 if decision == "approve" else -.35
        with self.connect() as db:
            rows = db.execute("SELECT id,name,category,source,license,descriptor,analysis FROM sprite "
                              "WHERE (?='' OR category=?) ORDER BY created DESC", (category, category))
            results = []
            for row in rows:
                data = dict(row)
                if query and not any(query.casefold() in data[key].casefold() for key in ("name", "category", "source")):
                    continue
                desc = data.pop("descriptor")
                report = json.loads(data.pop("analysis"))
                m = report["measured"]
                estimates = report["estimated"]
                if lighting and estimates["lighting"]["direction"] != lighting:
                    continue
                if material and estimates["material"] != material:
                    continue
                if max_colors is not None and len(m["palette"]) > max_colors:
                    continue
                if dark_outline is not None and (m["outline_dark_fraction"] >= .45) != dark_outline:
                    continue
                data.update({"colors": len(m["palette"]), "dimensions": report["dimensions"], "estimated": estimates,
                             "contrast": m["contrast"], "dark_outline": m["outline_dark_fraction"]})
                if target is not None:
                    distance = float(np.linalg.norm(target - np.asarray(json.loads(desc))))
                    data.update({"distance": distance, "similarity": 1. / (1. + distance)})
                if data["id"] in preference:
                    data["preference_adjustment"] = preference[data["id"]]
                results.append(data)
                if target is None and not preference and len(results) >= limit:
                    break
        if target is not None or preference:
            results.sort(key=lambda result: result.get("distance", 0.) - result.get("preference_adjustment", 0.))
        return results[:limit]

    def style(self, name, reference_ids, category=""):
        from collections import Counter
        if not 1 <= len(reference_ids) <= 100 or not name.strip():
            raise ValueError("Informe o nome e entre uma e 100 referências")
        loaded = [self.reference(identifier) for identifier in dict.fromkeys(reference_ids)]
        references = [data for data, _ in loaded]
        reports = [item["analysis"] for item in references]
        colors = Counter()
        for report in reports:
            for c in report["measured"]["palette"]:
                colors[tuple(c["rgba"])] += c["fraction"]
        modes = lambda values: Counter(values).most_common(1)[0][0]
        average = lambda name: float(np.mean([r["measured"][name] for r in reports]))
        profile = {"reference_ids": [r["id"] for r in references], "name": name, "category": category,
                   "resolution": modes(tuple(r["dimensions"]) for r in reports),
                   "lighting": modes(r["estimated"]["lighting"]["direction"] for r in reports),
                   "material": modes(r["estimated"]["material"] for r in reports),
                   "perspective": modes(r["estimated"]["perspective"] for r in reports),
                   "color_count": float(np.mean([len(r["measured"]["palette"]) for r in reports])),
                   "contrast": average("contrast"), "detail_density": average("detail_density"),
                   "outline_dark_fraction": average("outline_dark_fraction"),
                   "palette": [list(color) for color, _ in colors.most_common(12)],
                   "aspect_ratio": float(np.mean([r["measured"]["silhouette"]["aspect_ratio"] for r in reports])),
                   "descriptors": [analysis.descriptor(pixels).tolist() for _, pixels in loaded]}
        profile["id"] = uuid4().hex
        with self.connect() as db:
            db.execute("INSERT INTO style VALUES(?,?,?,?,?,?)", (profile["id"], name, category,
                       dump(profile["reference_ids"]), dump(profile), utc()))
        return profile

    def styles(self):
        with self.connect() as db:
            return [json.loads(row["profile"]) for row in db.execute("SELECT profile FROM style ORDER BY created DESC")]

    def record_preference(self, profile, decision, left_id=None, right_id=None, context=None, note=""):
        if decision not in ("approve", "reject", "left", "right", "palette", "silhouette", "low_contrast",
                            "too_detailed", "incompatible", "shading"):
            raise ValueError("Preferência desconhecida")
        if not profile or decision in ("left", "right") and (not left_id or not right_id or left_id == right_id):
            raise ValueError("Perfil ou par inválido")
        with self.connect() as db:
            row = db.execute("INSERT INTO preference(profile,left_id,right_id,decision,context,note,created) "
                             "VALUES(?,?,?,?,?,?,?)", (profile, left_id, right_id, decision, dump(context or {}), note, utc()))
            return row.lastrowid

    def preferences(self, profile, limit=100):
        with self.connect() as db:
            results = [dict(row) for row in db.execute(
                "SELECT * FROM preference WHERE profile=? ORDER BY id DESC LIMIT ?", (profile, limit))]
        for row in results:
            row["context"] = json.loads(row["context"])
        return results

    def preference_bias(self, profile, criteria):
        samples, target = [], []
        for record in self.preferences(profile, 250):
            row = record["context"]
            sign = -1 if record["decision"] in ("right", "reject") else 1
            if record["decision"] in ("left", "right") and isinstance(row.get("left"), dict) and isinstance(row.get("right"), dict):
                samples.append([float(row["left"].get(k, 0)) - float(row["right"].get(k, 0)) for k in criteria])
            elif record["decision"] in ("approve", "reject") and isinstance(row.get("metrics"), dict):
                samples.append([float(row["metrics"].get(k, .5)) - .5 for k in criteria])
            elif record["decision"] in ("palette", "silhouette", "low_contrast", "too_detailed"):
                criterion = {"palette": "colors", "silhouette": "silhouette",
                             "low_contrast": "contrast", "too_detailed": "detail"}[record["decision"]]
                samples.append([float(key == criterion) for key in criteria])
            else:
                continue
            target.append(sign)
        if not samples:
            return {}
        x, y = np.asarray(samples), np.asarray(target)
        coefficients = np.linalg.solve(x.T @ x + np.eye(len(criteria)) * 4, x.T @ y)
        return {key: float(value) for key, value in zip(criteria, coefficients)}

    def save_session(self, title, state, identifier=None):
        identifier = identifier or uuid4().hex
        with self.connect() as db:
            db.execute("INSERT INTO session VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                       "title=excluded.title,state=excluded.state,updated=excluded.updated",
                       (identifier, title, dump(state), utc()))
        return identifier

    def append_event(self, identifier, category, payload):
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM session WHERE id=?", (identifier,)).fetchone():
                raise ValueError("Sessão inexistente")
            db.execute("INSERT INTO event(session_id,type,payload,created) VALUES(?,?,?,?)",
                       (identifier, category, dump(payload), utc()))

    def sessions(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT id,title,updated FROM session ORDER BY updated DESC")]

    def session(self, identifier):
        with self.connect() as db:
            row = db.execute("SELECT * FROM session WHERE id=?", (identifier,)).fetchone()
            if not row:
                raise ValueError("Sessão inexistente")
            events = [dict(event) for event in db.execute("SELECT type,payload,created FROM event "
                                                         "WHERE session_id=? ORDER BY id", (identifier,))]
        return {**dict(row), "state": json.loads(row["state"]),
                "events": [{**e, "payload": json.loads(e["payload"])} for e in events]}

    def start_experiment(self, config):
        identifier = uuid4().hex
        with self.connect() as db:
            db.execute("INSERT INTO experiment VALUES(?,?,?,?,?)", (identifier, "running", dump(config), "{}", utc()))
        return identifier

    def save_experiment(self, identifier, report, candidates):
        with self.connect() as db:
            db.execute("UPDATE experiment SET status=?, report=?, updated=? WHERE id=?",
                       (report["status"], dump(report), utc(), identifier))
            db.executemany("INSERT OR REPLACE INTO candidate VALUES(?,?,?,?)", (
                (identifier, candidate.id, png_bytes(candidate.pixels), dump(candidate.summary())) for candidate in candidates))

    def experiments(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT id,status,updated FROM experiment ORDER BY updated DESC LIMIT 250")]

    def experiment(self, identifier):
        with self.connect() as db:
            row = db.execute("SELECT * FROM experiment WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise ValueError("Experimento inexistente")
        return {**dict(row), "config": json.loads(row["config"]), "report": json.loads(row["report"])}

    def candidate(self, identifier, candidate_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM candidate WHERE experiment=? AND id=?", (identifier, candidate_id)).fetchone()
        if row is None:
            raise ValueError("Candidato inexistente")
        return json.loads(row["details"]), from_png(row["png"])

    def export_dataset(self, root, ids):
        root = Path(root)
        rows = []
        for identifier in dict.fromkeys(ids):
            data, pixels = self.reference(identifier)
            path = root / (identifier + ".png")
            from .imaging import atomic_file
            with atomic_file(path) as temporary:
                temporary.write_bytes(png_bytes(pixels))
            rows.append({**data, "file": path.name})
        json_file(root / "manifest.json", {"format": "pixelstudio/dataset/1", "references": rows})
        return {"count": len(rows), "directory": str(root)}
