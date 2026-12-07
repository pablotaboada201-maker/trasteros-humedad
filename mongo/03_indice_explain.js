// Trasteros con control de humedad · MongoDB (Atlas) · 3. Índice justificado con explain
// En Compass, conectada a Atlas
//
// Patrón de acceso que lo justifica: el técnico abre una unidad y ve sus lecturas del último mes
// (P1/P5 en la aplicación), y el pipeline 1 ordena por unidad y día. Sin índice, cada consulta de
// una unidad recorre las ~9 300 cubetas de la colección; con { unidad_id: 1, dia: -1 } lee solo
// las de esa unidad, ya ordenadas de la más reciente a la más antigua.
// No se miran los milisegundos, sino totalDocsExamined y la etapa del plan.
db = db.getSiblingDB("trasteros");
const filtro = { unidad_id: "U092", dia: { $gte: new Date("2026-10-01T00:00:00Z") } };
const orden = { dia: -1 };

// 1. SIN índice: la etapa tiene que ser COLLSCAN y se examinan todas las cubetas.
print("SIN índice");
const sinIndice = db.lecturas_dia.find(filtro).sort(orden).explain("executionStats");
print("devueltos: " + sinIndice.executionStats.nReturned +
      " | documentos examinados: " + sinIndice.executionStats.totalDocsExamined);
printjson(sinIndice.queryPlanner.winningPlan);

// 2. Se crea el índice compuesto: primero la igualdad (unidad_id), luego el orden (dia).
db.lecturas_dia.createIndex({ unidad_id: 1, dia: -1 }, { name: "unidad_dia" });

// 3. CON índice: la etapa tiene que ser IXSCAN y se examinan solo las cubetas de U092.
print("CON índice");
const conIndice = db.lecturas_dia.find(filtro).sort(orden).explain("executionStats");
print("devueltos: " + conIndice.executionStats.nReturned +
      " | documentos examinados: " + conIndice.executionStats.totalDocsExamined);
printjson(conIndice.queryPlanner.winningPlan);

// Para repetir la prueba desde el principio, borrar antes el índice: db.lecturas_dia.dropIndex("unidad_dia") //Grupo_trastero
