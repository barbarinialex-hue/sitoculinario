# ===============================================
# CONFIGURAZIONE DATABASE MySQL
# ===============================================
# Questo file contiene i parametri di connessione al database MySQL
# Viene importato da app.py per configurare la connessione

# Host del database (server MySQL su Aiven - cloud hosting)
# È l'indirizzo del server dove risiede il database
MYSQL_HOST = 'mysql-21d9f0f9-iisgalvanimi-8e81.b.aivencloud.com'

# Porta di connessione al database MySQL (default è 3306, ma Aiven usa 13692)
MYSQL_PORT = 13692

# Nome utente per accedere al database
MYSQL_USER = 'avnadmin'

# Password per accedere al database
# (In produzione, non mettere password direttamente nel codice!)
MYSQL_PASSWORD = 'AVNS_xogXO8BBfCghY5AJ2nn'

# Nome del database da utilizzare
MYSQL_DB = 'CucinaItalianaDB'