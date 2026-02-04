from flask import Flask, render_template, request, url_for, session, redirect, flash # <-- Aggiungi session, redirect e flash
from flask_mysqldb import MySQL
import config

app = Flask(__name__)
app.secret_key = 'una_chiave_segreta_molto_difficile' # Aggiungi questa riga!

# Caricamento configurazione dal tuo file config.py
app.config['MYSQL_HOST'] = config.MYSQL_HOST
app.config['MYSQL_USER'] = config.MYSQL_USER
app.config['MYSQL_PASSWORD'] = config.MYSQL_PASSWORD
app.config['MYSQL_DB'] = config.MYSQL_DB
app.config['MYSQL_PORT'] = config.MYSQL_PORT

mysql = MySQL(app)

@app.route('/')
def index():
    # Recuperiamo il filtro genere dalla barra di ricerca (se presente)
    genere_filtrato = request.args.get('genere')
    cur = mysql.connection.cursor()
    
    # Query avanzata: Calcola costo totale, prende la foto e filtra per genere
    query = """
    SELECT R.ID_Ricetta, R.Titolo, MIN(M.URL_File), 
           SUM(I.PrezzoUnitario * CAST(REPLACE(CI.Quantita, 'g', '') AS DECIMAL) / 1000) as CostoTotale,
           GROUP_CONCAT(DISTINCT G.NomeGenere SEPARATOR ', ') as Generi
    FROM RICETTE R
    LEFT JOIN MULTIMEDIA M ON R.ID_Ricetta = M.ID_Ricetta AND M.Tipo = 'Foto'
    LEFT JOIN COMPOSIZIONE_INGREDIENTI CI ON R.ID_Ricetta = CI.ID_Ricetta
    LEFT JOIN INGREDIENTI I ON CI.ID_Ingrediente = I.ID_Ingrediente
    LEFT JOIN CLASSIFICAZIONE_GENERI CG ON R.ID_Ricetta = CG.ID_Ricetta
    LEFT JOIN GENERI G ON CG.ID_Genere = G.ID_Genere
    """
    
    if genere_filtrato:
        query += f" WHERE G.NomeGenere = '{genere_filtrato}' "
    
    query += " GROUP BY R.ID_Ricetta"
    
    cur.execute(query)
    ricette = cur.fetchall()
    
    # Prendiamo tutti i generi per popolare il menu a tendina del filtro
    cur.execute("SELECT NomeGenere FROM GENERI")
    tutti_generi = cur.fetchall()
    
    cur.close()
    return render_template('index.html', ricette=ricette, generi=tutti_generi)

@app.route('/ricetta/<int:id>')
def dettaglio_ricetta(id):
    cur = mysql.connection.cursor()
    
    # Aggiungi R.ID_Ricetta all'inizio della SELECT
    cur.execute("""
        SELECT R.ID_Ricetta, R.Titolo, R.DescrizionePreparazione, 
        SUM(I.PrezzoUnitario * CAST(REPLACE(CI.Quantita, 'g', '') AS DECIMAL) / 1000)
        FROM RICETTE R
        JOIN COMPOSIZIONE_INGREDIENTI CI ON R.ID_Ricetta = CI.ID_Ricetta
        JOIN INGREDIENTI I ON CI.ID_Ingrediente = I.ID_Ingrediente
        WHERE R.ID_Ricetta = %s
        GROUP BY R.ID_Ricetta
    """, (id,))
    info = cur.fetchone()

    # 2. Generi
    cur.execute("""
        SELECT G.NomeGenere FROM GENERI G 
        JOIN CLASSIFICAZIONE_GENERI CG ON G.ID_Genere = CG.ID_Genere 
        WHERE CG.ID_Ricetta = %s
    """, (id,))
    lista_generi = cur.fetchall()

    # 3. Ingredienti (QUELLI CHE MANCAVANO!)
    cur.execute("""
        SELECT I.NomeIngrediente, CI.Quantita 
        FROM COMPOSIZIONE_INGREDIENTI CI
        JOIN INGREDIENTI I ON CI.ID_Ingrediente = I.ID_Ingrediente
        WHERE CI.ID_Ricetta = %s
    """, (id,))
    lista_ingredienti = cur.fetchall()

    # 4. Vini
    cur.execute("""
        SELECT V.NomeVino, AV.AnnataConsigliata, V.Tipo
        FROM ABBINAMENTO_VINI AV
        JOIN VINI V ON AV.ID_Vino = V.ID_Vino
        WHERE AV.ID_Ricetta = %s
    """, (id,))
    lista_vini = cur.fetchall()

    cur.close()
    
    # Assicurati che i nomi qui a sinistra (ricetta, generi, ecc.) 
    # siano quelli che usi nel file HTML
    return render_template('ricetta.html', 
                           ricetta=info, 
                           generi=lista_generi, 
                           ingredienti=lista_ingredienti, 
                           vini=lista_vini)

@app.route('/aggiungi_carrello', methods=['POST'])
def aggiungi_carrello():
    # PROTEZIONE CARRELLO
    # REQUISITO: Impedire l'aggiunta se non autenticato
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    # Recupero dati dal form della pagina ricetta
    id_ricetta = request.form.get('id_ricetta')
    titolo = request.form.get('titolo')
    num_persone = int(request.form.get('num_persone', 1))
    id_vino = request.form.get('id_vino') # Può essere None
    prezzo_unitario = float(request.form.get('prezzo_ricetta'))
    prezzo_vino = float(request.form.get('prezzo_vino', 0))

    # Calcolo parziale
    costo_parziale = (prezzo_unitario * num_persone) + prezzo_vino

    # Inizializza carrello se non esiste
    if 'carrello' not in session:
        session['carrello'] = []

    # Aggiunta elemento
    item = {
        'id_ricetta': id_ricetta,
        'titolo': titolo,
        'num_persone': num_persone,
        'id_vino': id_vino,
        'costo_parziale': costo_parziale
    }
    
    # Flask trick: per modificare una lista in sessione bisogna riassegnarla
    cart = session['carrello']
    cart.append(item)
    session['carrello'] = cart
    
    return redirect(url_for('visualizza_carrello'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        cur = mysql.connection.cursor()
        cur.execute("SELECT ID_Utente, Username FROM UTENTI WHERE Email = %s AND Password = %s", (email, password))
        utente = cur.fetchone()
        cur.close()

        if utente:
            session['logged_in'] = True
            session['id_utente'] = utente[0]
            session['username'] = utente[1]
            # La tabella UTENTI potrebbe non avere la colonna 'Nome' — usiamo lo Username come nome visualizzato
            session['nome'] = utente[1]
            return redirect(url_for('index'))
        else:
            flash("Credenziali non valide. Riprova.", "danger")
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear() # Cancella tutta la sessione, incluso il carrello
    return redirect(url_for('index'))

@app.route('/carrello')
def visualizza_carrello():
    carrello = session.get('carrello', [])
    totale = sum(item['costo_parziale'] for item in carrello)
    return render_template('carrello.html', carrello=carrello, totale=totale)

@app.route('/checkout', methods=['POST'])
def checkout():
    # Verifica che il carrello esista e non sia vuoto
    if 'carrello' not in session or not session['carrello']:
        return "Carrello vuoto", 400

    carrello = session['carrello']
    # Calcola il totale sommando i parziali di ogni riga
    totale = sum(item['costo_parziale'] for item in carrello)
    
    cur = mysql.connection.cursor()
    try:
        # 1. Crea la testata dell'ordine
        # Usiamo ID_Utente = 1 come default (puoi cambiarlo se hai un sistema di login)
        cur.execute("INSERT INTO ORDINI (ID_Utente, Totale_Complessivo) VALUES (%s, %s)", (1, totale))
        id_ordine = cur.lastrowid

        # 2. Inserisci ogni riga del carrello nel dettaglio ordine
        for item in carrello:
            # Gestione ID_Vino: se è vuoto, "None" o mancante, lo settiamo a None
            # Questo evita l'errore 1366 (Incorrect integer value)
            id_vino = item.get('id_vino')
            if not id_vino or id_vino == "" or id_vino == "None":
                id_vino = None 

            cur.execute("""
                INSERT INTO DETTAGLIO_ORDINI (ID_Ordine, ID_Ricetta, ID_Vino, Num_Persone, Prezzo_Parziale)
                VALUES (%s, %s, %s, %s, %s)
            """, (
                id_ordine, 
                item['id_ricetta'], 
                id_vino, 
                item['num_persone'], 
                item['costo_parziale']
            ))
        
        # Se tutte le insert sono andate bene, confermiamo i cambiamenti
        mysql.connection.commit()
        
        # Svuotiamo il carrello dalla sessione dopo l'acquisto
        session.pop('carrello', None)
        
        # Mostriamo la pagina di successo
        return render_template('conferma.html', id_ordine=id_ordine)

    except Exception as e:
        # Se qualcosa va storto, annulliamo tutto per non avere ordini "a metà"
        mysql.connection.rollback()
        return f"Errore durante l'acquisto: {str(e)}", 500
    finally:
        cur.close()
@app.route('/rimuovi_articolo/<int:index>')
def rimuovi_articolo(index):
    if 'carrello' in session:
        cart = session['carrello']
        if 0 <= index < len(cart):
            cart.pop(index) # Rimuove l'elemento alla posizione cliccata
            session['carrello'] = cart
    return redirect(url_for('visualizza_carrello'))

@app.route('/svuota_carrello')
def svuota_carrello():
    session.pop('carrello', None)
    return redirect(url_for('visualizza_carrello'))

if __name__ == '__main__':
    app.run(debug=True)