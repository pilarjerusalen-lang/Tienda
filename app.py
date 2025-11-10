from flask import Flask, render_template, request, redirect, session, url_for, flash, jsonify
import sqlite3, os, datetime

app = Flask(__name__)
app.secret_key = 'clave_secreta_prod'
DB = os.path.join(os.path.dirname(__file__), 'database.db')

def get_db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    if not os.path.exists(DB):
        con = get_db()
        cur = con.cursor()
        cur.execute("""
            CREATE TABLE usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT UNIQUE NOT NULL,
                contraseña TEXT NOT NULL,
                rol TEXT NOT NULL CHECK(rol IN ('admin','usuario'))
            );
        """)
        cur.execute("""
            CREATE TABLE productos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                precio REAL NOT NULL
            );
        """)
        cur.execute("""
            CREATE TABLE deudas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario_id INTEGER NOT NULL,
                producto_id INTEGER,
                monto REAL NOT NULL,
                fecha TEXT NOT NULL,
                descripcion TEXT,
                estado TEXT,
                FOREIGN KEY(usuario_id) REFERENCES usuarios(id),
                FOREIGN KEY(producto_id) REFERENCES productos(id)
            );
        """)
        # seed users
        cur.execute("INSERT INTO usuarios (nombre, contraseña, rol) VALUES (?,?,?)", ('admin','admin','admin'))
        cur.execute("INSERT INTO usuarios (nombre, contraseña, rol) VALUES (?,?,?)", ('juan','juan123','usuario'))
       
        con.commit()
        con.close()

init_db()

@app.route('/')
def index():
    if 'usuario' in session:
        if session.get('rol') == 'admin':
            return redirect(url_for('admin_dashboard'))
        else:
            return redirect(url_for('usuario_panel'))
    return render_template('login.html')

@app.route('/login', methods=['POST'])
def login_post():
    nombre = request.form['nombre']
    contraseña = request.form['password']
    con = get_db()
    cur = con.cursor()
    cur.execute("SELECT * FROM usuarios WHERE nombre=? AND contraseña=?", (nombre, contraseña))
    user = cur.fetchone()
    con.close()
    if user:
        session['usuario'] = user['nombre']
        session['rol'] = user['rol']
        session['user_id'] = user['id']
        flash('Bienvenido, ' + user['nombre'])
        if user['rol'] == 'admin':
            return redirect(url_for('admin_dashboard'))
        else:
            return redirect(url_for('usuario_panel'))
    flash('Usuario o contraseña incorrectos')
    return redirect(url_for('index'))

@app.route('/logout')
def logout():
    session.clear()
    flash('Sesión cerrada')
    return redirect(url_for('index'))

# Admin routes
@app.route('/admin')
def admin_dashboard():
    if session.get('rol') != 'admin':
        flash('Acceso denegado')
        return redirect(url_for('index'))
    con = get_db()
    cur = con.cursor()
    cur.execute("SELECT u.id, u.nombre, u.rol, IFNULL(SUM(d.monto),0) as deuda_total FROM usuarios u LEFT JOIN deudas d ON u.id=d.usuario_id GROUP BY u.id ORDER BY u.nombre")
    usuarios = cur.fetchall()
    cur.execute("SELECT * FROM productos ORDER BY nombre")
    productos = cur.fetchall()
    # list all debts with user and product names
    cur.execute("""SELECT d.id, u.nombre as usuario, p.nombre as producto, d.monto, d.fecha, d.descripcion
                   FROM deudas d JOIN usuarios u ON u.id=d.usuario_id LEFT JOIN productos p ON p.id=d.producto_id
                   ORDER BY d.fecha DESC""")
    deudas = cur.fetchall()
    con.close()
    return render_template('admin.html', usuarios=usuarios, productos=productos, deudas=deudas)

@app.route('/admin/usuarios/nuevo', methods=['GET','POST'])
def admin_nuevo_usuario():
    if session.get('rol') != 'admin':
        return redirect(url_for('index'))
    if request.method == 'POST':
        nombre = request.form['nombre']
        contraseña = request.form['contraseña']
        rol = request.form['rol']
        con = get_db()
        cur = con.cursor()
        try:
            cur.execute("INSERT INTO usuarios (nombre, contraseña, rol) VALUES (?,?,?)", (nombre, contraseña, rol))
            con.commit()
            flash('Usuario creado')
        except Exception as e:
            flash('Error: ' + str(e))
        con.close()
        return redirect(url_for('admin_dashboard'))
    return render_template('registrar_usuario.html')

@app.route('/admin/productos/nuevo', methods=['GET','POST'])
def admin_nuevo_producto():
    if session.get('rol') != 'admin':
        return redirect(url_for('index'))
    if request.method == 'POST':
        nombre = request.form['nombre']
        precio = float(request.form['precio'])
        con = get_db()
        cur = con.cursor()
        try:
            cur.execute("INSERT INTO productos (nombre, precio) VALUES (?,?)", (nombre, precio))
            con.commit()
            flash('Producto añadido')
        except Exception as e:
            flash('Error: ' + str(e))
        con.close()
        return redirect(url_for('admin_dashboard'))
    return render_template('registrar_producto.html')

@app.route('/admin/deudas/agregar', methods=['POST'])
def admin_agregar_deuda():
    if session.get('rol') != 'admin':
        return redirect(url_for('index'))
    usuario_id = int(request.form['usuario_id'])
    producto_id = int(request.form['producto_id'])
    fecha = request.form.get('fecha') or datetime.date.today().isoformat()
    descripcion = request.form.get('descripcion','')
    con = get_db()
    cur = con.cursor()
    # get product price
    cur.execute("SELECT precio, nombre FROM productos WHERE id=?", (producto_id,))
    p = cur.fetchone()
    if not p:
        flash('Producto no encontrado')
        con.close()
        return redirect(url_for('admin_dashboard'))
    monto = float(p['precio'])
    descripcion_final = descripcion or f'Compra: {p["nombre"]}'
    cur.execute("INSERT INTO deudas (usuario_id, producto_id, monto, fecha, descripcion) VALUES (?,?,?,?,?)",
                (usuario_id, producto_id, monto, fecha, descripcion_final))
    con.commit()
    con.close()
    flash('Deuda registrada (monto cargado desde producto)')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/deudas/eliminar/<int:did>', methods=['POST'])
def admin_eliminar_deuda(did):
    if session.get('rol') != 'admin':
        return redirect(url_for('index'))
    con = get_db()
    cur = con.cursor()
    cur.execute("DELETE FROM deudas WHERE id=?", (did,))
    con.commit()
    con.close()
    flash('Deuda eliminada')
    return redirect(url_for('admin_dashboard'))

# Usuario panel
@app.route('/usuario')
def usuario_panel():
    if 'usuario' not in session or session.get('rol') != 'usuario':
        return redirect(url_for('index'))
    uid = session.get('user_id')
    con = get_db()
    cur = con.cursor()
    cur.execute("SELECT u.nombre, IFNULL(SUM(d.monto),0) as deuda_total FROM usuarios u LEFT JOIN deudas d ON u.id=d.usuario_id WHERE u.id=?", (uid,))
    resumen = cur.fetchone()
    cur.execute("""SELECT d.id, p.nombre as producto, d.monto, d.fecha, d.descripcion
                   FROM deudas d LEFT JOIN productos p ON p.id=d.producto_id
                   WHERE d.usuario_id=? ORDER BY d.fecha DESC""", (uid,))
    deudas = cur.fetchall()
    con.close()
    return render_template('usuario.html', resumen=resumen, deudas=deudas)

# helper route to get product price via AJAX
@app.route('/producto/<int:pid>/precio')
def producto_precio(pid):
    con = get_db()
    cur = con.cursor()
    cur.execute("SELECT precio FROM productos WHERE id=?", (pid,))
    p = cur.fetchone()
    con.close()
    if p:
        return jsonify({'precio': p['precio']})
    return jsonify({'precio': None}), 404

if __name__ == '__main__':
    app.run(debug=True)
