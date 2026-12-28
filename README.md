# Cartelera

Un chat que se sabe tu biblioteca de Jellyfin y te ayuda a elegir qué ver. Se le puede pedir por género, por estado de ánimo, por el rato que tengas, por parecido con otra o por una escena que recuerdes.

- «Tengo hora y media y quiero algo tenso, pero nada de terror»
- «Algo como Interstellar, pero más corto»
- «La del hombre que vive en un plató sin saberlo»
- «¿En qué orden veo Evangelion?» · «¿Qué series tengo incompletas?»

En marcha: [chat-ia.davidsmh.es](https://chat-ia.davidsmh.es)

## Cómo funciona

```
mensaje ──► entender ──► buscar ──► elegir y explicar ──► fichas
            (IA+reglas)  (código)   (IA, por número)
```

1. **Entender** (`plan.py`, `planner.py`). Un modelo pequeño convierte la conversación en un filtro: tipo, género, años, duración, personas, parecido… Las reglas del código mandan en lo que está dicho con todas las letras y, si lo entienden todo, ni se llama al modelo.
2. **Buscar** (`search.py`). Filtros exactos sobre el catálogo real y orden por afinidad: vectores (`bge-m3`), etiquetas de tema y tono, y nota. Si nada cumple todo, suelta condiciones de menos a más importante y lo dice.
3. **Elegir** (`writer.py`). Otro modelo escoge entre diez candidatos y explica por qué. Contesta con el número y el título, el código comprueba que casan y la ficha sale de ahí: **no puede enseñar una película que no esté**.

Las cuentas, las comparaciones y las temporadas que faltan las hace el código, no el modelo.

**Si la IA falla**, entra un segundo modelo cuando el primero tarda más de 2,5 s; y si no hay ninguno, o se acaba el presupuesto del día, contesta con las reglas y lo avisa en pantalla.

**Privacidad.** La conversación y lo que marcas como visto se quedan en el navegador. El servidor no guarda nada de quien pregunta.

## Ponerlo en marcha

```bash
cp .env.example .env        # y rellenar
docker compose up -d
```

El volumen `/data` guarda una copia del catálogo, los vectores y el gasto del día. Se puede borrar: se rehace solo.

## Desarrollo

```bash
pip install -r requirements.txt && python app.py      # API en :3752
npm install && npm run dev                            # web en :5173
python -m unittest discover tests
python tests/banco.py http://127.0.0.1:3752 data/biblioteca.json   # 60 conversaciones de verdad (gasta neuronas)
```

| Ruta | Qué da |
|---|---|
| `POST /api/chat` | La respuesta, por SSE: `plan`, `texto`, `ficha`, `motivo`, `borrar`, `error`, `fin` |
| `GET /api/inicio` | Cifras y carteles de la portada |
| `GET /api/titulo/<id>` | Ficha completa |
| `GET /img/<clase>/<id>-<etiqueta>.webp` | Imágenes de Jellyfin, solo de títulos del catálogo |
| `GET /api/health` | Estado, títulos cargados y neuronas gastadas hoy |

Servidor en Flask, web en React sin librerías de componentes.
