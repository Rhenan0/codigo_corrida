from reportlab.pdfgen import canvas
from flask import send_file
import io
from flask import Flask, render_template, request, redirect, session, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func

app = Flask(__name__)
app.secret_key = "sprintzone_2026"

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# =========================
# MODELS
# =========================

class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    date = db.Column(db.String(50))
    city = db.Column(db.String(100))
    location = db.Column(db.String(150))
    image = db.Column(db.String(150))
    logo = db.Column(db.String(200))  

    distances = db.relationship('Distance', backref='event', cascade="all, delete")


class Distance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50))
    price = db.Column(db.Float)

    event_id = db.Column(db.Integer, db.ForeignKey('event.id'))


class Runner(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(db.String(100))
    email = db.Column(db.String(100))

    age = db.Column(db.Integer)
    cpf = db.Column(db.String(20))

    gender = db.Column(db.String(20))
    category = db.Column(db.String(50))

    distance_id = db.Column(db.Integer, db.ForeignKey('distance.id'))
    distance = db.relationship('Distance')

    bib_number = db.Column(db.Integer)
    paid = db.Column(db.Boolean, default=False)
    time = db.Column(db.Float)


class ContactMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100))
    message = db.Column(db.Text)


# =========================
# CRIAR BANCO
# =========================

with app.app_context():
    db.create_all()

    if not Event.query.first():

        evento1 = Event(
            name="Corrida Cidade São Paulo",
            date="20/05/2026",
            city="São Paulo - SP",
            location="Parque Ibirapuera",
            image="evento1.png"
        )

        evento2 = Event(
            name="Night Run Campinas",
            date="15/06/2026",
            city="Campinas - SP",
            location="Lagoa do Taquaral",
            image="evento2.png"
        )

        db.session.add_all([evento1, evento2])
        db.session.commit()

        db.session.add_all([
            Distance(name="5KM", price=79.90, event_id=evento1.id),
            Distance(name="10KM", price=99.90, event_id=evento1.id),
            Distance(name="5KM", price=89.90, event_id=evento2.id),
            Distance(name="21KM", price=129.90, event_id=evento2.id)
        ])

        db.session.commit()


# =========================
# ROTAS
# =========================

@app.route("/")
def home():

    events = Event.query.all()

    return render_template(
        "index.html",
        events=events
    )

@app.route("/evento/<int:event_id>")
def evento(event_id):

    event = Event.query.get_or_404(event_id)

    distances = Distance.query.filter_by(event_id=event_id).all()

    return render_template(
        "evento.html",
        event=event,
        distances=distances
    )

@app.route("/confirmacao/<int:id>")
def confirmacao(id):

    runner = Runner.query.get_or_404(id)

    distance = runner.distance
    event = distance.event

    return render_template(
        "confirmacao.html",
        runner=runner,
        event=event,
        distance=distance
    )


@app.route("/register", methods=["POST"])
def register():

    name = request.form["name"]
    age = request.form["age"]
    category = request.form["category"]
    cpf = request.form["cpf"]
    session["cpf"] = cpf
    gender = request.form["gender"]
    email = request.form["email"]

    distance_id = int(request.form["distance_id"])

    last_runner = Runner.query.filter_by(distance_id=distance_id)\
        .order_by(Runner.bib_number.desc())\
        .first()

    bib = 1 if not last_runner else last_runner.bib_number + 1

    runner = Runner(
        name=name,
        email=email,
        age=age,
        cpf=cpf,
        gender=gender,
        category=category,
        distance_id=distance_id,
        bib_number=bib,
        paid=False
    )

    db.session.add(runner)
    db.session.commit()

    return redirect(f"/confirmacao/{runner.id}")

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        if username == "admin" and password == "123":
            session["admin"] = True
            return redirect("/admin")

    return render_template("login.html")


# =========================
# ADMIN
# =========================

@app.route("/admin")
def admin():

    if not session.get("admin"):
        return redirect("/login")

    eventos = Event.query.all()
    resumo_eventos = []

    for evento in eventos:

        dist_ids = [d.id for d in evento.distances]

        total = Runner.query.filter(
            Runner.distance_id.in_(dist_ids)
        ).count()

        masculino = Runner.query.filter(
            Runner.distance_id.in_(dist_ids),
            Runner.gender == "Masculino"
        ).count()

        feminino = Runner.query.filter(
            Runner.distance_id.in_(dist_ids),
            Runner.gender == "Feminino"
        ).count()

        pagos = Runner.query.filter(
            Runner.distance_id.in_(dist_ids),
            Runner.paid == True
        ).count()

        resumo_eventos.append({
            "evento": evento,
            "total": total,
            "masculino": masculino,
            "feminino": feminino,
            "pagos": pagos
        })

    # Estatísticas globais (para os cards do topo)
    total = Runner.query.count()
    masculino = Runner.query.filter(Runner.gender == "Masculino").count()
    feminino = Runner.query.filter(Runner.gender == "Feminino").count()
    pagos = Runner.query.filter(Runner.paid == True).count()

    # Filtro de busca
    busca = request.args.get("busca", "").strip()
    race = request.args.get("race", "").strip()
    page = request.args.get("page", 1, type=int)

    query = Runner.query.join(Distance)

    if busca:
        query = query.filter(Runner.name.ilike(f"%{busca}%"))

    if race:
        query = query.filter(Distance.name == race)

    query = query.order_by(Runner.id.desc())

    try:
        runners = query.paginate(page=page, per_page=15, error_out=False)
    except AttributeError:
        runners = db.paginate(query, page=page, per_page=15, error_out=False)

    distancias_disponiveis = [d[0] for d in db.session.query(Distance.name).distinct().all()]

    dados = db.session.query(
        Distance.name,
        func.count(Runner.id)
    ).join(Runner, Runner.distance_id == Distance.id)\
     .group_by(Distance.name).all()

    labels = [d[0] for d in dados]
    values = [d[1] for d in dados]

    return render_template(
        "admin.html",
        resumo_eventos=resumo_eventos,
        runners=runners,
        total=total,
        masculino=masculino,
        feminino=feminino,
        pagos=pagos,
        busca=busca,
        race=race,
        distancias_disponiveis=distancias_disponiveis,
        labels=labels,
        values=values
    )


@app.route("/admin/confirm/<int:id>", methods=["POST"])
def admin_confirm(id):

    if not session.get("admin"):
        return redirect("/login")

    runner = Runner.query.get_or_404(id)
    runner.paid = True
    db.session.commit()

    return redirect(request.referrer or "/admin")


@app.route("/export")
def export():

    if not session.get("admin"):
        return redirect("/login")

    import csv

    runners = Runner.query.all()

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ID", "Nome", "Email", "CPF", "Idade", "Gênero", "Categoria", "Distância", "Nº Peito", "Status"])

    for r in runners:
        writer.writerow([
            r.id, r.name, r.email, r.cpf, r.age, r.gender, r.category,
            r.distance.name if r.distance else "",
            r.bib_number,
            "Pago" if r.paid else "Pendente"
        ])

    mem = io.BytesIO()
    mem.write(buffer.getvalue().encode("utf-8-sig"))
    mem.seek(0)

    return send_file(
        mem,
        as_attachment=True,
        download_name="inscritos.csv",
        mimetype="text/csv"
    )


@app.route("/admin/eventos")
def admin_eventos():

    if not session.get("admin"):
        return redirect("/login")

    eventos = Event.query.all()

    return render_template("admin_events.html", eventos=eventos)


@app.route("/create-event", methods=["POST"])
def create_event():

    if not session.get("admin"):
        return redirect("/login")

    name = request.form["name"]
    date = request.form["date"]
    city = request.form.get("city", "")
    location = request.form.get("location", "")
    image = request.form.get("image", "hero.png")
    distance_name = request.form.get("distance_name")
    distance_price = request.form.get("distance_price")

    evento = Event(
        name=name,
        date=date,
        city=city,
        location=location,
        image=image
    )

    db.session.add(evento)
    db.session.commit()

    if distance_name and distance_price:
        distancia = Distance(
            name=distance_name,
            price=float(distance_price),
            event_id=evento.id
        )
        db.session.add(distancia)
        db.session.commit()

    return redirect("/admin/eventos")


@app.route("/delete-event/<int:id>", methods=["POST"])
def delete_event(id):

    if not session.get("admin"):
        return redirect("/login")

    evento = Event.query.get_or_404(id)

    dist_ids = [d.id for d in evento.distances]

    Runner.query.filter(Runner.distance_id.in_(dist_ids)).delete(synchronize_session=False)

    db.session.delete(evento)
    db.session.commit()

    return redirect("/admin/eventos")


@app.route("/delete/<int:id>", methods=["POST"])
def delete(id):

    runner = Runner.query.get_or_404(id)
    db.session.delete(runner)
    db.session.commit()

    return redirect("/admin")


@app.route("/cadastre-evento")
def cadastre_evento():
    return render_template("cadastre_evento.html")


@app.route("/duvidas")
def duvidas():
    return render_template("duvidas.html")


@app.route("/contato", methods=["GET", "POST"])
def contato():

    if request.method == "POST":

        nome = request.form["name"]
        email = request.form["email"]
        mensagem = request.form["message"]

        contato_msg = ContactMessage(
            name=nome,
            email=email,
            message=mensagem
        )

        db.session.add(contato_msg)
        db.session.commit()

        flash("Mensagem enviada! Em breve entraremos em contato.")
        return redirect("/contato")

    return render_template("contato.html")


@app.route("/sobre")
def sobre():
    return render_template("sobre.html")

@app.route("/ranking")
def ranking():

    ranking = Runner.query.filter(
        Runner.time != None
    ).order_by(Runner.time.asc()).all()

    return render_template("ranking.html", ranking=ranking)


@app.route("/logout")
def logout():

    session.pop("admin", None)
    return redirect("/")


@app.route("/meus-pedidos", methods=["GET", "POST"])
def meus_pedidos():

    if request.method == "POST":
        cpf = request.form.get("cpf")
        session["cpf"] = cpf
    else:
        cpf = session.get("cpf")

    if not cpf:
        return render_template("meus_pedidos.html", runners=None, busca_feita=False)

    runners = Runner.query.filter_by(cpf=cpf).all()

    return render_template(
        "meus_pedidos.html",
        runners=runners,
        busca_feita=True
    )

@app.route("/inscricao/<int:event_id>")
def inscricao(event_id):

    distance_id = request.args.get("distance_id")

    evento = Event.query.get_or_404(event_id)
    distancia = Distance.query.get(distance_id)

    return render_template(
        "inscricao.html",
        evento=evento,
        distancia=distancia
    )


    distance_id = request.args.get("distance_id")

    evento = Event.query.get_or_404(event_id)
    distancia = Distance.query.get(distance_id)

    return render_template(
        "inscricao.html",
        evento=evento,
        distancia=distancia
    )

@app.route("/comprovante/<int:id>")
def comprovante(id):

    runner = Runner.query.get_or_404(id)

    buffer = io.BytesIO()

    pdf = canvas.Canvas(buffer)

    pdf.setFont("Helvetica", 14)

    pdf.drawString(100,750,"Comprovante de Inscrição")

    pdf.drawString(100,700,f"Nome: {runner.name}")

    pdf.drawString(100,670,f"Corrida: {runner.distance.name}")

    pdf.drawString(100,640,f"Número de peito: {runner.bib_number}")

    status = "Pago" if runner.paid else "Pendente"

    pdf.drawString(100,610,f"Status: {status}")

    pdf.save()

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="comprovante.pdf",
        mimetype="application/pdf"
    )

@app.route("/pagar/<int:id>")
def pagar(id):

    runner = Runner.query.get_or_404(id)

    runner.paid = True

    db.session.commit()

    return redirect(f"/confirmacao/{runner.id}")

# =========================
# RODAR APP
# =========================

if __name__ == "__main__":
    app.run(debug=True)
