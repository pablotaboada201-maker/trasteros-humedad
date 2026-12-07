// Trasteros con control de humedad · MongoDB (Atlas) · 1. Colecciones y validador $jsonSchema
// Ejecutar en Compass, conectada a Atlas
// Después se importan los dos JSON de datos/mongo/ (colección -> Add data -> Import JSON).
db = db.getSiblingDB("trasteros");
db.lecturas_dia.drop();
db.unidades.drop();                 // la colección unidades la crea la importación, sin validador

// Una cubeta por unidad y día (patrón Bucket): como mucho 24 lecturas, una por hora.
db.createCollection("lecturas_dia", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["unidad_id", "dia", "lecturas"],
      properties: {
        unidad_id: { bsonType: "string" },
        dia: { bsonType: "date" },
        lecturas: {
          bsonType: "array",
          maxItems: 24,
          items: {
            bsonType: "object",
            required: ["ts", "humedad"],
            properties: {
              ts: { bsonType: "date" },
              humedad: { bsonType: ["number", "null"], minimum: 0, maximum: 100 }   // null: el sensor no pudo medir
            }
          }
        }
      }
    }
  }
});

// Prueba del validador: una humedad de 140,5 % (un código de error del sensor) tiene que dar error.
db.lecturas_dia.insertOne({
  unidad_id: "U001", dia: new Date("2099-01-01"),
  lecturas: [{ ts: new Date("2099-01-01T00:00:00Z"), humedad: 140.5 }]
});
//Grupo_trasteros
