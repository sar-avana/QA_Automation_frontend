from flask import Flask, render_template, request, redirect, url_for, flash
from config import Config
from models import db, QAConfig
from datetime import datetime
import os


app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)

# ---------- Helper: initialize DB ----------
@app.cli.command("init-db")
def init_db():
    with app.app_context():
        db.create_all()
        print("✅ Database tables created!")

# ---------- Home: redirect to /view ----------
@app.route("/")
def home():
    return redirect(url_for("view_configs"))

# ---------- VIEW page ----------
@app.route("/view", methods=["GET"])
def view_configs():
    # distinct db list for dropdown
    dbs = db.session.query(QAConfig.db_name).distinct().order_by(QAConfig.db_name).all()
    dbs = [r[0] for r in dbs]

    selected_db = request.args.get("db") or None
    schemas = []
    selected_schema = request.args.get("schema") or None
    results = []

    if selected_db:
        # distinct schemas for the selected DB
        schemas_q = db.session.query(QAConfig.schema_name).filter(QAConfig.db_name == selected_db).distinct().order_by(QAConfig.schema_name).all()
        schemas = [r[0] for r in schemas_q if r[0] is not None]

    if selected_db and selected_schema:
        # show entries that match both db & schema
        results = QAConfig.query.filter_by(db_name=selected_db, schema_name=selected_schema).order_by(QAConfig.id.desc()).all()
    elif selected_db and not selected_schema:
        # if only db chosen, show all entries for that DB
        results = QAConfig.query.filter_by(db_name=selected_db).order_by(QAConfig.id.desc()).all()

    return render_template("view.html", dbs=dbs, schemas=schemas, selected_db=selected_db, selected_schema=selected_schema, results=results)


# ---------- ADD page ----------
@app.route("/add", methods=["GET", "POST"])
def add_config():
    if request.method == "POST":
        db_name = request.form.get("db_name", "").strip()
        schema_name = request.form.get("schema_name", "").strip() or None
        fabric = request.form.get("fabric", "").strip() or None
        ta = request.form.get("ta", "").strip() or None
        email = request.form.get("email", "").strip()

        # validation: DB and email mandatory
        if not db_name:
            flash("Database (DB) is required.", "danger")
            return redirect(url_for("add_config"))
        if not email:
            flash("Email is required.", "danger")
            return redirect(url_for("add_config"))

        new_cfg = QAConfig(
            db_name=db_name,
            schema_name=schema_name,
            fabric=fabric,
            ta=ta,
            email=email,
            status=""  # keep blank initially
        )
        db.session.add(new_cfg)
        db.session.commit()
        flash("Config added successfully.", "success")
        return redirect(url_for("view_configs"))

    return render_template("add.html")

from flask import send_file
import io
import pandas as pd
from werkzeug.utils import secure_filename
from models import QAConfig

@app.route("/bulk_upload", methods=["GET", "POST"])
def bulk_upload():
    if request.method == "POST":
        if 'file' not in request.files:
            flash("No file part in the request.", "danger")
            return redirect(request.url)

        file = request.files['file']
        if file.filename == "":
            flash("No file selected.", "danger")
            return redirect(request.url)

        if file and file.filename.endswith(".csv"):
            filename = secure_filename(file.filename)
            try:
                df = pd.read_csv(file)

                required_cols = {"db_name", "schema_name", "fabric", "ta", "email"}
                missing = required_cols - set(df.columns)
                if missing:
                    flash(f"Missing columns in CSV: {', '.join(missing)}", "danger")
                    return redirect(request.url)

                # ✅ Replace NaN with empty string
                df = df.fillna("")

                # ✅ Build a set of existing (db_name, schema_name) pairs
                existing_pairs = {
                    (cfg.db_name.lower(), (cfg.schema_name or "").lower())
                    for cfg in QAConfig.query.all()
                }

                # ✅ Also track DBs that exist without schema (to skip duplicates)
                existing_dbs = {
                    cfg.db_name.lower()
                    for cfg in QAConfig.query.filter(QAConfig.schema_name.is_(None)).all()
                }

                results = []
                added_count = 0

                for _, row in df.iterrows():
                    db_name = str(row.get("db_name", "")).strip()
                    schema_name = str(row.get("schema_name", "")).strip()
                    email = str(row.get("email", "")).strip()

                    # Skip if required fields missing
                    if not db_name or not email:
                        results.append({
                            "db_name": db_name,
                            "schema_name": schema_name,
                            "status": "Skipped - Missing required fields"
                        })
                        continue

                    # ✅ Check for duplicates
                    if schema_name:
                        key = (db_name.lower(), schema_name.lower())
                        if key in existing_pairs:
                            results.append({
                                "db_name": db_name,
                                "schema_name": schema_name,
                                "status": "Duplicate - DB+Schema exists"
                            })
                            continue
                    else:
                        if db_name.lower() in existing_dbs:
                            results.append({
                                "db_name": db_name,
                                "schema_name": schema_name,
                                "status": "Duplicate - DB exists without schema"
                            })
                            continue

                    # ✅ Add to DB
                    new_cfg = QAConfig(
                        db_name=db_name,
                        schema_name=schema_name or None,
                        fabric=str(row.get("fabric", "")).strip() or None,
                        ta=str(row.get("ta", "")).strip() or None,
                        email=email,
                        status=str(row.get("status", "")).strip() or None
                    )
                    db.session.add(new_cfg)
                    added_count += 1
                    results.append({
                        "db_name": db_name,
                        "schema_name": schema_name,
                        "status": "Uploaded"
                    })

                    # ✅ Update local sets to prevent same-file duplicates
                    existing_pairs.add((db_name.lower(), schema_name.lower()))
                    if not schema_name:
                        existing_dbs.add(db_name.lower())

                db.session.commit()

                # ✅ Create result CSV
                result_df = pd.DataFrame(results)
                result_filename = f"upload_result_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
                result_path = os.path.join("uploads", result_filename)
                os.makedirs("uploads", exist_ok=True)
                result_df.to_csv(result_path, index=False)

                flash(f"✅ Successfully uploaded {added_count} new records. Download the result file below.", "success")
                return send_file(result_path, as_attachment=True)

            except Exception as e:
                flash(f"Error processing CSV: {e}", "danger")
                return redirect(request.url)
        else:
            flash("Please upload a valid CSV file.", "danger")
            return redirect(request.url)

    return render_template("bulk_upload.html")




# ---------- UPDATE page (selection & list) ----------
@app.route("/update", methods=["GET"])
def update_page():
    # similar to view: let user select DB and Schema to edit existing records
    dbs = db.session.query(QAConfig.db_name).distinct().order_by(QAConfig.db_name).all()
    dbs = [r[0] for r in dbs]
    selected_db = request.args.get("db") or None
    schemas = []
    selected_schema = request.args.get("schema") or None
    results = []

    if selected_db:
        schemas_q = db.session.query(QAConfig.schema_name).filter(QAConfig.db_name == selected_db).distinct().order_by(QAConfig.schema_name).all()
        schemas = [r[0] for r in schemas_q if r[0] is not None]

    if selected_db and selected_schema:
        results = QAConfig.query.filter_by(db_name=selected_db, schema_name=selected_schema).order_by(QAConfig.id.desc()).all()
    elif selected_db and not selected_schema:
        results = QAConfig.query.filter_by(db_name=selected_db).order_by(QAConfig.id.desc()).all()

    return render_template("update.html", dbs=dbs, schemas=schemas, selected_db=selected_db, selected_schema=selected_schema, results=results)


# ---------- EDIT single record ----------
@app.route("/edit/<int:cfg_id>", methods=["GET", "POST"])
def edit_config(cfg_id):
    cfg = QAConfig.query.get_or_404(cfg_id)
    if request.method == "POST":
        cfg.schema_name = request.form.get("schema_name", "").strip() or None
        cfg.fabric = request.form.get("fabric", "").strip() or None
        cfg.ta = request.form.get("ta", "").strip() or None
        email = request.form.get("email", "").strip()
        if not email:
            flash("Email is required.", "danger")
            return redirect(url_for("edit_config", cfg_id=cfg_id))
        cfg.email = email

        # ✅ Add status update
        cfg.status = request.form.get("status", "").strip() or None

        db.session.commit()
        flash("Configuration updated.", "success")
        return redirect(url_for("update_page", db=cfg.db_name, schema=cfg.schema_name))
    return render_template("edit.html", cfg=cfg)


# ---------- (optional) delete route ----------
@app.route("/delete/<int:cfg_id>", methods=["POST"])
def delete_config(cfg_id):
    cfg = QAConfig.query.get_or_404(cfg_id)
    db.session.delete(cfg)
    db.session.commit()
    flash("Configuration deleted.", "warning")
    return redirect(url_for("update_page"))

# ---------- Run ----------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
