// Trasteros con control de humedad · MongoDB (Atlas) · 2. Pipelines de agregación
// La ejecutamos en el Compass, con los datos ya importados
db = db.getSiblingDB("trasteros");

// Pipeline 1 · P5: unidades en alerta ahora mismo (sus 3 últimas lecturas válidas superan el 65 %).
print("Pipeline 1 · P5: unidades en alerta");
printjson(db.lecturas_dia.aggregate([
  { $sort: { unidad_id: 1, dia: -1 } },                       // usa el índice { unidad_id: 1, dia: -1 }
  { $group: { _id: "$unidad_id", lecturas: { $first: "$lecturas" } } },   // la cubeta del último día
  { $unwind: "$lecturas" },                                     // una fila por lectura
  { $match: { "lecturas.humedad": { $ne: null } } },            // solo lecturas válidas
  { $sort: { _id: 1, "lecturas.ts": -1 } },                     // de la más reciente a la más antigua
  { $group: { _id: "$_id", ultima_lectura: { $first: "$lecturas.ts" },
              humedades: { $push: "$lecturas.humedad" } } },
  { $match: { "humedades.0": { $gt: 65 }, "humedades.1": { $gt: 65 }, "humedades.2": { $gt: 65 } } },
  { $project: { _id: 0, unidad: "$_id", ultima_lectura: 1, humedad_actual: { $arrayElemAt: ["$humedades", 0] } } },
  { $sort: { humedad_actual: -1 } }
]).toArray());

// Pipeline 2 · P4 (la parte de la humedad): las 10 unidades con más horas por encima del 65 % en el
// último mes, con su planta y tamaño, que se traen de la colección unidades ($lookup).
print("Pipeline 2 · P4: horas por encima del umbral en el último mes");
printjson(db.lecturas_dia.aggregate([
  { $unwind: "$lecturas" },                                     // una fila por lectura
  { $match: { "lecturas.humedad": { $gt: 65 } } },              // solo las horas por encima del umbral
  { $group: { _id: "$unidad_id", horas_sobre_umbral: { $sum: 1 } } },
  { $lookup: { from: "unidades", localField: "_id", foreignField: "_id", as: "ficha" } },
  { $unwind: "$ficha" },
  { $project: { _id: 0, unidad: "$_id", planta: "$ficha.planta", tamano: "$ficha.tipo", horas_sobre_umbral: 1 } },
  { $sort: { horas_sobre_umbral: -1 } },
  { $limit: 10 }
]).toArray());

// Recuento del pipeline 1: el mismo pipeline, con $count al final en lugar de listar las unidades.
print("Pipeline 1 · recuento de unidades en alerta");
printjson(db.lecturas_dia.aggregate([
  { $sort: { unidad_id: 1, dia: -1 } },
  { $group: { _id: "$unidad_id", lecturas: { $first: "$lecturas" } } },
  { $unwind: "$lecturas" },
  { $match: { "lecturas.humedad": { $ne: null } } },
  { $sort: { _id: 1, "lecturas.ts": -1 } },
  { $group: { _id: "$_id", humedades: { $push: "$lecturas.humedad" } } },
  { $match: { "humedades.0": { $gt: 65 }, "humedades.1": { $gt: 65 }, "humedades.2": { $gt: 65 } } },
  { $count: "unidades_en_alerta" }
]).toArray()); //Grupo_Trastero
