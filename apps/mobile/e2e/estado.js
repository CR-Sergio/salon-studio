// Maestro: lo que recibió el servidor
output.estado = http.get("http://127.0.0.1:8099/prueba/estado").body;
