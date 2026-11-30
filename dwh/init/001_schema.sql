CREATE TABLE IF NOT EXISTS dim_tiempo (
    fecha_id INTEGER PRIMARY KEY,
    fecha DATE NOT NULL UNIQUE,
    dia_semana SMALLINT NOT NULL CHECK (dia_semana BETWEEN 1 AND 7),
    mes SMALLINT NOT NULL CHECK (mes BETWEEN 1 AND 12),
    anio SMALLINT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_usuario (
    usuario_id BIGINT PRIMARY KEY,
    nombre TEXT NOT NULL,
    pais TEXT,
    fecha_registro TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_producto (
    producto_id BIGINT PRIMARY KEY,
    nombre TEXT NOT NULL,
    categoria TEXT,
    precio_actual NUMERIC(10, 2) NOT NULL CHECK (precio_actual >= 0)
);

CREATE TABLE IF NOT EXISTS fact_ventas (
    venta_item_id BIGINT PRIMARY KEY,
    venta_id BIGINT NOT NULL,
    fecha_id INTEGER NOT NULL REFERENCES dim_tiempo(fecha_id),
    usuario_id BIGINT NOT NULL REFERENCES dim_usuario(usuario_id),
    producto_id BIGINT NOT NULL REFERENCES dim_producto(producto_id),
    cantidad BIGINT NOT NULL CHECK (cantidad > 0),
    precio_unitario NUMERIC(10, 2) NOT NULL CHECK (precio_unitario >= 0),
    total_linea NUMERIC(12, 2) NOT NULL CHECK (total_linea >= 0)
);

CREATE INDEX IF NOT EXISTS ix_fact_ventas_venta_id ON fact_ventas(venta_id);
CREATE INDEX IF NOT EXISTS ix_fact_ventas_fecha_id ON fact_ventas(fecha_id);
CREATE INDEX IF NOT EXISTS ix_fact_ventas_usuario_id ON fact_ventas(usuario_id);
CREATE INDEX IF NOT EXISTS ix_fact_ventas_producto_id ON fact_ventas(producto_id);
