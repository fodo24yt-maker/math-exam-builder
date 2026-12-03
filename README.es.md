# math-exam-builder

[English](README.md) | **Español**

Un plugin de Claude que te prepara para exámenes de matemática. Le das tu material (parciales anteriores, apuntes, programa) y:

1. te dice **qué es lo más probable que salga**, y por qué;
2. arma un **plan de estudio día por día** según el tiempo que tenés, tu nivel y la nota que necesitás;
3. trabaja con vos como **profesor** todos los días: te explica, te toma, te genera **exámenes de práctica en PDF** parecidos al real y te los corrige.

> **Estado:** todas las skills están implementadas y se probaron de punta a punta con un curso real. En una prueba a ciegas contra un parcial real de 2025, los temas marcados como prioridad 1–2 cubrieron entre el 65 % y el 90 % de sus puntos, según cuánto material había. Ver [simulaciones](docs/examples/simulations.md) (en inglés).

## Cómo empezar

### 1. Qué necesitás

| | ¿Hace falta? | Para qué |
|---|---|---|
| Un plan pago de Claude (Pro, Max, Team o Enterprise) | **sí** | los plugins son para planes pagos |
| [Claude Code](https://docs.claude.com/en/docs/claude-code/setup): en la terminal, o en la pestaña **Code** de la app de escritorio de Claude | **sí** (la forma recomendada, ver [preguntas frecuentes](#preguntas-frecuentes)) | trabaja sobre una carpeta de tu computadora, así tu plan y tus exámenes se guardan de un día para otro |
| Python 3.8 o más nuevo ([python.org](https://www.python.org/downloads/); en Windows marcá "Add Python to PATH") | **sí** | los scripts del análisis y del plan. No hay que instalar paquetes |
| `pdftotext` (Poppler) | recomendado | lee muchos PDF como texto sin llenar la conversación |
| Node.js ([nodejs.org](https://nodejs.org)) y Chrome o Edge | opcional | genera los exámenes de práctica en PDF. Sin esto recibís un HTML para imprimir como PDF |

Para instalar Poppler: `sudo apt install poppler-utils` (Linux/WSL), `brew install poppler` (macOS), `winget install oschwartz10612.Poppler` (Windows).

### 2. Instalar el plugin (una vez por computadora)

En una terminal:

```bash
claude plugin marketplace add fodo24yt-maker/math-exam-builder
```

```bash
claude plugin install math-exam-builder@math-exam-builder
```

O, desde adentro de Claude Code: `/plugin marketplace add fodo24yt-maker/math-exam-builder` y después `/plugin install math-exam-builder@math-exam-builder`. Reiniciá Claude Code. A partir de ahí el plugin está disponible en todas las carpetas; no hay que activar nada.

### 3. Crear una carpeta para la materia y abrir Claude Code ahí

Una carpeta por materia (por ejemplo `Documentos/calculo-2`), que reusás para todos los parciales y el examen de esa materia. Abrí Claude Code en esa carpeta (terminal: `cd` a la carpeta y escribí `claude`; app de escritorio: elegí la carpeta al empezar una sesión) y escribí:

```
/math-exam-builder:start
```

Crea estas carpetas, revisa qué tenés instalado y te dice qué falta:

```
calculo-2/
├── data/
│   ├── past-exams/   parciales y exámenes anteriores de la materia   ← lo más importante
│   ├── reference/    el último parcial, o uno al que se va a parecer el real
│   ├── notes/        apuntes, teórico, diapositivas, prácticos
│   └── syllabus/     el programa de la materia o la lista de temas
└── output/           todo lo que genera el plugin (análisis, planes, exámenes)
```

### 4. Poner el material

Copiá tus archivos dentro de `data/`. Sirven PDF y fotos. Si no sabés en qué carpeta va algo, ponelo en cualquier lugar dentro de `data/`: el plugin se da cuenta de qué es cada archivo. **Cuantos más parciales anteriores de la misma materia, mejor.** Si no tenés nada, igual funciona: puede buscar el material público de la materia en la web (te pregunta antes).

### 5. Usarlo, hablando normal

Hablale a Claude como a una persona, en tu idioma. La skill correcta arranca sola.

| Paso | Skill | Qué decir, por ejemplo |
|---|---|---|
| 1. Qué va a salir | `visionary` | "Tengo el segundo parcial de Cálculo 2 el 12 de diciembre. ¿Qué es lo más probable que salga?" |
| 2. Plan día por día | `plan-maker` | "Armame un plan de estudio." Te pregunta cuántas horas tenés por día, cómo estás en cada tema y cuántos puntos necesitás |
| 3. Estudiar cada día | `teacher-math` | "¿Qué me toca hoy?", "Explicame la regla de la cadena", "Generame el examen de práctica", "Corregime el examen: …" (podés mandar fotos de lo que escribiste) |
| Después de un examen de práctica o de un mal día | `plan-maker` | "Actualizá el plan." |

Los resultados quedan en `output/`: `output/analysis/` (qué es probable que salga y por qué, `report.md`), `output/plans/` (tu plan, `plan_<fecha>.md`) y `output/exams/` (`exam.pdf`, y `solution.pdf` después de corregirlo). Para llamar a una skill por su nombre: `/math-exam-builder:visionary`, `/math-exam-builder:plan-maker`, `/math-exam-builder:teacher-math`.

### 6. Actualizar o desinstalar

```bash
claude plugin marketplace update math-exam-builder
```

```bash
claude plugin update math-exam-builder@math-exam-builder
```

Para sacarlo: `claude plugin uninstall math-exam-builder@math-exam-builder`.

## Preguntas frecuentes

**¿Hace falta Claude Code, o funciona en la app normal de Claude?**
Claude Code es la forma recomendada, y la única probada. El plugin también se puede agregar en la app de Claude (Personalizar → Plugins → Agregar → Agregar marketplace → `fodo24yt-maker/math-exam-builder`), y sus skills aparecen también en el chat y en Cowork. Pero el plugin guarda tu plan, el registro de lo que estudiaste y el historial de exámenes de práctica como archivos en la carpeta de la materia, y lee tu material de ahí. En un chat normal cada conversación tiene su propio espacio temporal: preguntar "qué va a salir" funciona si adjuntás los PDF, pero la parte del día a día (plan → sesiones → exámenes → plan actualizado) pierde la memoria entre chats. Cowork trabaja sobre una carpeta de tu computadora, así que debería andar como Claude Code; todavía no se probó.

**¿Consume más tokens que un chat normal?**
No por sí mismo. Instalado, suma unos 800 tokens a cada sesión (la descripción corta de cada skill, para que Claude sepa cuándo usarla). Las instrucciones completas de una skill (5–8 mil tokens) se cargan solo cuando se usa. Lo que más gasta es leer tu material, y ahí el plugin suele gastar menos que un chat: lee los PDF como texto y solo las partes que necesita. En las pruebas, 15 archivos (10 parciales, 4 prácticos y 175 páginas de notas) costaron unos 20 mil tokens de lectura, contra unos 200 mil de su texto completo, y más todavía como imágenes, que es lo que cuesta adjuntarlos en un chat. Un análisis completo con mucho material usó entre 70 y 90 mil tokens en total. Si no querés esos 800 tokens en sesiones que no tienen que ver con estudiar, apagalo con `claude plugin disable math-exam-builder@math-exam-builder` y volvé a prenderlo con `enable`.

**¿Dónde se instala el plugin? ¿Ahí pongo mis archivos?**
No. Al instalarlo se copia a una carpeta oculta de Claude (`~/.claude/plugins/`) que no tenés que tocar. Tus archivos van en tu propia carpeta de la materia (paso 3), donde quieras.

**¿Tengo que activar las skills o escribir comandos?**
No. Una vez instaladas están disponibles en todas las carpetas. Abrí Claude Code en la carpeta de la materia y hablá normal; la skill correcta arranca sola. Los comandos (`/math-exam-builder:start` y los demás) son atajos: `start` conviene usarlo la primera vez.

**¿Una carpeta por materia o una para todo?**
Una por materia, que reusás para los parciales y el examen de esa materia: el plugin separa cada evaluación (`output/plans/calculo2_P1/`, `calculo2_P2/`…) y el historial de exámenes de práctica le sirve para no repetir ejercicios. No mezcles materias en una carpeta: lee todo lo que hay en `data/`, y los parciales de otra materia arruinarían la predicción.

**¿Es confiable la predicción?**
Es una apuesta fundamentada, no una garantía. Cuenta lo que tomaron en parciales anteriores, le da más peso a los recientes y suma lo que se trabajó este semestre. Además se mide a sí misma: esconde los últimos parciales, los predice y te dice con honestidad si no le gana a simplemente contar cuántas veces salió cada tema. El plan siempre deja tiempo para los temas menos probables.

**¿Y si no tengo material?**
Decile la materia y la facultad. Busca las páginas públicas del curso (programas, parciales anteriores abiertos a todos), nunca nada que pida usuario y contraseña, y nunca listas de estudiantes ni de notas. Igual es mejor pedirles el material a compañeros o bajarlo del campus virtual del curso.

**¿Mi material es privado?**
Tus archivos quedan en tu computadora. Claude solo ve lo que lee durante la conversación, como con cualquier archivo que le muestres.

**No me generó el PDF del examen de práctica.**
Falta Node.js o un navegador. Abrí `exam.html` en Chrome o Edge e imprimilo como PDF (Ctrl+P → Guardar como PDF), o instalá Node.js.

**"python3: command not found" (Windows).**
Instalá Python desde python.org marcando "Add Python to PATH". Claude usa `python` o `py -3` si no encuentra `python3`.

**Tarda mucho leyendo los PDF o se llena la conversación.**
Instalá `pdftotext` (paso 1).

**Algo no anduvo o se puede mejorar.**
Abrí un [issue](https://github.com/fodo24yt-maker/math-exam-builder/issues) contando qué pediste y qué pasó.

## Cómo funciona

Estudiar para un examen de matemática suele fallar por tres lados: no sabés qué es lo más importante, no sabés cómo repartir el tiempo, o nunca practicás en condiciones de examen. Cada skill ataca uno de esos problemas; `start` prepara la carpeta.

```
          material (apuntes, parciales anteriores, programa)
                          │
                          ▼
                   ┌─────────────┐
                   │  visionary  │  qué es probable que salga
                   └──────┬──────┘
                          │ prioridades
                          ▼
                   ┌─────────────┐
                   │ plan-maker  │  plan de estudio día por día
                   └──────┬──────┘
                          │ calendario + pedidos de examen
                          ▼
                   ┌──────────────┐
                   │ teacher-math │  sesiones de estudio, exámenes de práctica, corrección
                   └──────┬───────┘
                          │ registro de sesiones + errores
                          └──────────► vuelve al plan-maker ("actualizá el plan")
```

### `visionary` (el analista)

Pasa los parciales anteriores año por año, una fila por ejercicio, y cada tipo de ejercicio y cada demostración se vuelve un *ítem*. `skills/visionary/scripts/visionary.py` (solo usa la biblioteca estándar de Python) estima la probabilidad de que salga cada ítem: un modelo Beta-Binomial que pesa más lo reciente y corrige con lo que pasa en el resto de los ítems, una cadena de Markov por ítem para los temas que rotan, lo que se dio este semestre en el teórico y en los prácticos y lo que dijeron los docentes, un juicio sobre el nivel esperado de las demostraciones, y una restricción para que las probabilidades sean coherentes con el tamaño del examen. Una prueba sobre los últimos parciales (los esconde y los predice) informa con honestidad qué tan bien acierta comparado con métodos simples. Detalles: [statistical-model.md](skills/visionary/references/statistical-model.md) (en inglés).

Resultados en `output/analysis/<materia>_<evaluación>/`: `predictions.csv` / `.json` (los ítems ordenados, con probabilidad, intervalo del 80 %, confianza, prioridad y explicación), `exam_blueprint.csv` (el examen más probable, ejercicio por ejercicio) y `report.md` (el análisis para el estudiante).

### `plan-maker` (el planificador)

Pone el tiempo donde rinde: primero los temas de prioridad 1, empezando por los más flojos, con aprendizaje, práctica, repasos espaciados, demostraciones escritas de memoria, exámenes de práctica y un repaso final. Compara el plan con la nota que necesitás y te dice claramente si el tiempo no alcanza. Después de cada examen de práctica o día de estudio lee tus errores y replanifica en base a ellos. Detalles: [allocation-model.md](skills/plan-maker/references/allocation-model.md), [ejemplo](docs/examples/plan-maker/README.md) (en inglés).

### `teacher-math` (el profesor)

Da las sesiones que el plan puso para hoy (ejemplos resueltos, por qué funciona un método, práctica guiada, demostraciones de memoria, tarjetas de definiciones, técnica de múltiple opción, ejercicios contra reloj, remedios para errores abiertos), siempre haciéndote intentar primero. Genera exámenes de práctica que siguen lo que pide el plan (`variety`, `reinforce` o `mock`) y el formato del examen real, resuelve cada ejercicio antes de entregarlo, lleva un historial para no repetir planteos, y corrige tus respuestas registrando cada error y su causa para el plan. Detalles: [docs/teacher-math.md](docs/teacher-math.md) (en inglés).

## Estructura del proyecto

```
math-exam-builder/
├── .claude-plugin/        # plugin.json y marketplace.json
├── skills/
│   ├── start/             # prepara la carpeta de la materia y explica los pasos
│   ├── visionary/         # analiza el material y predice qué importa
│   ├── plan-maker/        # arma el plan de estudio día por día
│   └── teacher-math/      # da las sesiones, genera y corrige exámenes
├── data/, output/         # modelo de carpeta de materia (start las crea en la tuya)
├── docs/                  # guías, ejemplos y resultados de las simulaciones
├── README.md, README.es.md
└── LICENSE
```

Para correr los tests (desde el repositorio): `python3 skills/visionary/scripts/test_visionary.py`, `test_extract_text.py` en la misma carpeta, y `python3 skills/plan-maker/scripts/test_plan_maker.py`.

## Próximos pasos

- [x] Skills `visionary`, `plan-maker` y `teacher-math`
- [x] Manifiesto del plugin, instalación desde GitHub con un comando y skill `start` para la primera vez
- [x] Guías de uso y ejemplos en `docs/`
- [x] Simulaciones de punta a punta con un curso real, incluida una prueba a ciegas contra un parcial real
- [x] Probarlo en la app de Claude (Cowork y chat)
- [ ] Comentarios de estudiantes que lo usen en un examen real

## Licencia

Ver [LICENSE](LICENSE).
