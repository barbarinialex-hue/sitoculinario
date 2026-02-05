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

# Crea la connessione al database MySQL
mysql = MySQL(app)

# ===============================================
# ROTTA HOME - Pagina principale con ricette
# ===============================================
@app.route('/')  # Rotta "/" - URL principale del sito
def index():
    # Recupera il genere filtrato dalla barra di ricerca (se l'utente ha scelto un filtro)
    # Se non c'è, genere_filtrato sarà None
    genere_filtrato = request.args.get('genere')
    
    # Crea un cursore per eseguire query SQL
    cur = mysql.connection.cursor()
    
    # Query complessa che:
    # - SELECT: estrae ID ricetta, titolo, prima foto, costo totale e generi
    # - FROM RICETTE: tabella principale
    # - LEFT JOIN MULTIMEDIA: collega le foto alla ricetta
    # - LEFT JOIN COMPOSIZIONE_INGREDIENTI: collega gli ingredienti
    # - LEFT JOIN INGREDIENTI: prende il prezzo di ogni ingrediente
    # - LEFT JOIN CLASSIFICAZIONE_GENERI e GENERI: collega i generi della ricetta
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
    
    # Se l'utente ha filtrato per genere, aggiungi una clausola WHERE
    if genere_filtrato:
        query += f" WHERE G.NomeGenere = '{genere_filtrato}' "
    
    # Raggruppa i risultati per ricetta (usa GROUP BY con la clausola SELECT)
    query += " GROUP BY R.ID_Ricetta"
    
    # Esegui la query e prendi tutti i risultati
    cur.execute(query)
    ricette = cur.fetchall()
    
    # Recupera tutti i generi disponibili per popolare il menu a tendina del filtro
    cur.execute("SELECT NomeGenere FROM GENERI")
    tutti_generi = cur.fetchall()
    
    # Chiudi il cursore per liberare risorse
    cur.close()
    
    # Renderizza il template HTML passando le ricette e i generi
    return render_template('index.html', ricette=ricette, generi=tutti_generi)

# ===============================================
# ROTTA DETTAGLIO RICETTA - Pagina di una singola ricetta
# ===============================================
@app.route('/ricetta/<int:id>')  # Rotta dinamica: /ricetta/1, /ricetta/2, ecc.
def dettaglio_ricetta(id):
    # Crea un cursore per le query
    cur = mysql.connection.cursor()
    
    # ========== QUERY 1: Informazioni principali della ricetta ==========
    # Estrae: ID ricetta, titolo, descrizione della preparazione e costo totale
    # Calcolato sommando (prezzo ingrediente * quantità)
    cur.execute("""
        SELECT R.ID_Ricetta, R.Titolo, R.DescrizionePreparazione, 
        SUM(I.PrezzoUnitario * CAST(REPLACE(CI.Quantita, 'g', '') AS DECIMAL) / 1000)
        FROM RICETTE R
        JOIN COMPOSIZIONE_INGREDIENTI CI ON R.ID_Ricetta = CI.ID_Ricetta
        JOIN INGREDIENTI I ON CI.ID_Ingrediente = I.ID_Ingrediente
        WHERE R.ID_Ricetta = %s
        GROUP BY R.ID_Ricetta
    """, (id,))
    info = cur.fetchone()  # Prende una sola riga di risultati (è una ricetta unica)

    # ========== QUERY 2: Generi della ricetta ==========
    # Estrae tutti i generi associati a questa ricetta
    # Esempio: "Italiana", "Vegetariana"
    cur.execute("""
        SELECT G.NomeGenere FROM GENERI G 
        JOIN CLASSIFICAZIONE_GENERI CG ON G.ID_Genere = CG.ID_Genere 
        WHERE CG.ID_Ricetta = %s
    """, (id,))
    lista_generi = cur.fetchall()

    # ========== QUERY 3: Ingredienti della ricetta ==========
    # Estrae il nome e la quantità di ogni ingrediente
    # Esempio: "Farina 500g", "Uova 3 pezzi"
    cur.execute("""
        SELECT I.NomeIngrediente, CI.Quantita 
        FROM COMPOSIZIONE_INGREDIENTI CI
        JOIN INGREDIENTI I ON CI.ID_Ingrediente = I.ID_Ingrediente
        WHERE CI.ID_Ricetta = %s
    """, (id,))
    lista_ingredienti = cur.fetchall()

    # ========== QUERY 4: Vini consigliati per la ricetta ==========
    # Estrae i vini abbinati a questa ricetta con annata consigliata e tipo
    # Esempio: "Chianti 2018 - Rosso"
    cur.execute("""
        SELECT V.NomeVino, AV.AnnataConsigliata, V.Tipo
        FROM ABBINAMENTO_VINI AV
        JOIN VINI V ON AV.ID_Vino = V.ID_Vino
        WHERE AV.ID_Ricetta = %s
    """, (id,))
    lista_vini = cur.fetchall()

    # Chiudi il cursore
    cur.close()
    
    # Renderizza il template ricetta.html passando tutti i dati raccolti
    return render_template('ricetta.html', 
                           ricetta=info, 
                           generi=lista_generi, 
                           ingredienti=lista_ingredienti, 
                           vini=lista_vini)

# ===============================================
# ROTTA AGGIUNGI CARRELLO - Aggiunge una ricetta al carrello
# ===============================================
@app.route('/aggiungi_carrello', methods=['POST'])  # Accetta solo richieste POST
def aggiungi_carrello():
    # ========== CONTROLLO AUTENTICAZIONE ==========
    # Controlla se l'utente è loggato
    # Se non loggato, lo reindirizza alla pagina di login
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    # ========== RECUPERO DATI DAL FORM ==========
    # Estrae i dati inviati dalla pagina ricetta.html tramite POST
    id_ricetta = request.form.get('id_ricetta')  # ID della ricetta aggiunta
    titolo = request.form.get('titolo')  # Nome della ricetta
    num_persone = int(request.form.get('num_persone', 1))  # Numero di persone (default 1)
    id_vino = request.form.get('id_vino')  # ID del vino scelto (può essere vuoto)
    prezzo_unitario = float(request.form.get('prezzo_ricetta'))  # Prezzo della ricetta
    prezzo_vino = float(request.form.get('prezzo_vino', 0))  # Prezzo del vino (default 0)

    # ========== CALCOLO DEL PREZZO PARZIALE ==========
    # Moltiplica il prezzo della ricetta per il numero di persone e aggiunge il vino
    costo_parziale = (prezzo_unitario * num_persone) + prezzo_vino

    # ========== INIZIALIZZAZIONE CARRELLO ==========
    # Se il carrello non esiste ancora nella sessione, lo crea (lista vuota)
    if 'carrello' not in session:
        session['carrello'] = []

    # ========== CREAZIONE ELEMENTO CARRELLO ==========
    # Crea un dizionario con i dati dell'articolo da aggiungere
    item = {
        'id_ricetta': id_ricetta,
        'titolo': titolo,
        'num_persone': num_persone,
        'id_vino': id_vino,
        'costo_parziale': costo_parziale
    }
    
    # ========== AGGIUNTA AL CARRELLO ==========
    # Trucco di Flask: per modificare una lista in sessione bisogna riassegnarla
    # (non basta fare session['carrello'].append())
    cart = session['carrello']  # Prende il carrello dalla sessione
    cart.append(item)  # Aggiunge il nuovo articolo
    session['carrello'] = cart  # Risalva il carrello nella sessione
    
    # Reindirizza alla pagina del carrello per mostrare il risultato
    return redirect(url_for('visualizza_carrello'))

# ===============================================
# ROTTA LOGIN - Permette agli utenti di autenticarsi
# ===============================================
@app.route('/login', methods=['GET', 'POST'])  # GET: mostra form | POST: processa login
def login():
    # Se è una richiesta POST, significa che l'utente ha inviato il form
    if request.method == 'POST':
        # Recupera email e password dal form
        email = request.form['email']
        password = request.form['password']
        
        # Crea un cursore per la query database
        cur = mysql.connection.cursor()
        
        # Cerca l'utente nel database con email e password corrispondenti
        cur.execute("SELECT ID_Utente, Username FROM UTENTI WHERE Email = %s AND Password = %s", (email, password))
        utente = cur.fetchone()  # Prende il primo risultato (dovrebbe essere uno solo)
        cur.close()

        # Se l'utente esiste
        if utente:
            # Salva i dati nella sessione (resta logged-in finché chiude il browser o fa logout)
            session['logged_in'] = True  # Marca l'utente come autenticato
            session['id_utente'] = utente[0]  # Salva l'ID dell'utente
            session['username'] = utente[1]  # Salva il nome utente
            session['nome'] = utente[1]  # Usa username anche come nome visualizzato
            # Reindirizza alla home page
            return redirect(url_for('index'))
        else:
            # Se le credenziali sono sbagliate, mostra un messaggio di errore
            flash("Credenziali non valide. Riprova.", "danger")
    
    # Se è una richiesta GET o se il login è fallito, mostra il form di login
    return render_template('login.html')

# ===============================================
# ROTTA LOGOUT - Disconnette l'utente
# ===============================================
@app.route('/logout')  # Rotta semplice GET
def logout():
    # Cancella tutta la sessione (logged_in, id_utente, username, carrello, ecc.)
    # In questo modo l'utente è completamente disconnesso e il carrello viene svuotato
    session.clear()
    # Reindirizza alla home page
    return redirect(url_for('index'))

# ===============================================
# ROTTA VISUALIZZA CARRELLO - Mostra il carrello
# ===============================================
@app.route('/carrello')  # Rotta semplice GET
def visualizza_carrello():
    # Recupera il carrello dalla sessione (se non esiste, usa lista vuota)
    carrello = session.get('carrello', [])
    # Calcola il totale sommando il costo parziale di ogni articolo
    totale = sum(item['costo_parziale'] for item in carrello)
    # Renderizza il template carrello.html con i dati
    return render_template('carrello.html', carrello=carrello, totale=totale)

# ===============================================
# ROTTA CHECKOUT - Processa l'ordine
# ===============================================
@app.route('/checkout', methods=['POST'])  # Accetta solo richieste POST
def checkout():
    # ========== VALIDAZIONE CARRELLO ==========
    # Controlla che il carrello esista e non sia vuoto
    if 'carrello' not in session or not session['carrello']:
        return "Carrello vuoto", 400  # Errore 400: richiesta non valida

    # Recupera il carrello dalla sessione
    carrello = session['carrello']
    # Calcola il totale sommando tutti i parziali
    totale = sum(item['costo_parziale'] for item in carrello)
    
    # Crea un cursore per le operazioni database
    cur = mysql.connection.cursor()
    try:
        # ========== STEP 1: Crea la testata dell'ordine ==========
        # Inserisce un nuovo ordine nella tabella ORDINI
        # ID_Utente = 1 (default, può essere cambiato se hai un sistema di login avanzato)
        cur.execute("INSERT INTO ORDINI (ID_Utente, Totale_Complessivo) VALUES (%s, %s)", (1, totale))
        # Recupera l'ID dell'ordine appena creato (auto-increment)
        id_ordine = cur.lastrowid

        # ========== STEP 2: Inserisci il dettaglio dell'ordine ==========
        # Per ogni articolo nel carrello, crea una riga nella tabella DETTAGLIO_ORDINI
        for item in carrello:
            # Estrae l'ID del vino (può essere None, "", "None", ecc.)
            id_vino = item.get('id_vino')
            
            # Validazione ID_Vino: se è vuoto o "None", lo imposta a None
            # Questo evita l'errore 1366 (Incorrect integer value)
            if not id_vino or id_vino == "" or id_vino == "None":
                id_vino = None 

            # Inserisce una riga nel dettaglio ordini
            cur.execute("""
                INSERT INTO DETTAGLIO_ORDINI (ID_Ordine, ID_Ricetta, ID_Vino, Num_Persone, Prezzo_Parziale)
                VALUES (%s, %s, %s, %s, %s)
            """, (
                id_ordine,  # ID dell'ordine appena creato
                item['id_ricetta'],  # ID della ricetta
                id_vino,  # ID del vino (può essere None)
                item['num_persone'],  # Numero di persone
                item['costo_parziale']  # Prezzo parziale
            ))
        
        # ========== STEP 3: Salva i cambiamenti ==========
        # Se tutte le INSERT sono andate bene, conferma i cambiamenti nel database
        mysql.connection.commit()
        
        # ========== STEP 4: Pulisci il carrello ==========
        # Rimuove il carrello dalla sessione dopo l'acquisto completato
        session.pop('carrello', None)
        
        # ========== STEP 5: Mostra conferma ==========
        # Renderizza la pagina di conferma con l'ID ordine
        return render_template('conferma.html', id_ordine=id_ordine)

    except Exception as e:
        # ========== GESTIONE ERRORI ==========
        # Se qualcosa va storto durante l'inserimento, annulla tutte le operazioni (ROLLBACK)
        # In questo modo non crei ordini parziali/corrotti nel database
        mysql.connection.rollback()
        return f"Errore durante l'acquisto: {str(e)}", 500  # Errore 500: errore server
    finally:
        # Chiudi il cursore per liberare risorse (sempre, anche se c'è un'eccezione)
        cur.close()

# ===============================================
# ROTTA RIMUOVI ARTICOLO - Rimuove un articolo dal carrello
# ===============================================
@app.route('/rimuovi_articolo/<int:index>')  # Rotta dinamica: /rimuovi_articolo/0, /rimuovi_articolo/1, ecc.
def rimuovi_articolo(index):
    # Controlla che il carrello esista nella sessione
    if 'carrello' in session:
        # Recupera il carrello
        cart = session['carrello']
        # Verifica che l'indice sia valido (tra 0 e la lunghezza del carrello)
        if 0 <= index < len(cart):
            cart.pop(index)  # Rimuove l'elemento alla posizione specificata
            session['carrello'] = cart  # Risalva il carrello nella sessione
    # Reindirizza alla pagina del carrello per mostrare l'aggiornamento
    return redirect(url_for('visualizza_carrello'))

# ===============================================
# ROTTA SVUOTA CARRELLO - Svuota completamente il carrello
# ===============================================
@app.route('/svuota_carrello')  # Rotta semplice GET
def svuota_carrello():
    # Rimuove il carrello dalla sessione
    session.pop('carrello', None)
    # Reindirizza alla pagina del carrello (ora vuoto)
    return redirect(url_for('visualizza_carrello'))

# ===============================================
# AVVIO DELL'APPLICAZIONE
# ===============================================
# Questo codice viene eseguito solo quando il file viene avviato direttamente
# (non quando viene importato come modulo da un altro file)
if __name__ == '__main__':
    # Avvia il server Flask in modalità debug
    # debug=True: ricarica automaticamente il server quando cambi il codice
    app.run(debug=True)