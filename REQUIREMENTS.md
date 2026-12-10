# Contracte del projecte

Aquest document defineix els requisits funcionals i tècnics d'Easy IR Remote Manager.

## Objectiu

Proporcionar comandaments remots reutilitzables a Home Assistant que transmetin senyals infrarojos a través de les entitats natives de la plataforma Infrared. La integració no implementa transports de fabricants, MQTT ni Zigbee.

## Requisits funcionals

1. Permetre crear diversos comandaments remots independents.
2. Cada comandament remot ha de tenir un nom i un ID d'entitat estable en anglès.
3. Cada comandament remot selecciona una entitat emissora `infrared.*`. No s'ha de prohibir que diversos comandaments remots comparteixin emissor.
4. Cada comandament remot conté grups de dispositius identificats per claus angleses.
5. Cada grup conté ordres identificades per claus angleses, amb un nom visible, format de senyal i dades.
6. La interfície d'opcions permet afegir, modificar i suprimir comandaments, grups i ordres; suprimir un grup també elimina les seves ordres.
7. El catàleg és persistent i queda aïllat per comandament remot.
8. Les ordres s'envien amb l'acció oficial `remote.send_command`; els IDs de grup i ordre s'interpreten en el context de l'entitat remota seleccionada.
9. Es poden eliminar ordres amb `remote.delete_command`.
10. Els errors d'emissor no disponible, IDs desconeguts i dades invàlides es comuniquen a Home Assistant.

## Formats de senyal

- Pronto Hex, mitjançant el parser natiu `ProntoCommand`.
- NEC amb adreça i ordre.
- Timings en microsegons amb signes alterns i freqüència de modulació explícita.
- Base64 après en format Tuya/Zosung, descodificat a timings signed abans d'enviar-lo amb l'API Infrared. La freqüència per defecte és 38 kHz, coherent amb el comportament del convertidor Zosung de Zigbee2MQTT.

Cap format es pot transmetre com a codi opac a través de l'API Infrared: els formats compatibles s'han de convertir en instàncies de `InfraredCommand` amb timings i modulació reals.

## Compatibilitat i arquitectura

- Versió mínima de Home Assistant: 2026.6.0, subjecte a verificació de l'API Infrared requerida. Aquesta versió requereix Python 3.14.2 o superior; CI executa el patch estable més recent de Python 3.14.
- Abans de configurar Easy IR Remote Manager, cal afegir el dispositiu IR a Home Assistant amb una integració compatible que creï una entitat emissora `infrared.*`. La integració Infrared és una capa de construcció i no es configura directament com si fos un dispositiu.
- La plataforma `remote` és la interfície pública per a automatitzacions i altres integracions.
- La transmissió delega a `InfraredEmitterConsumerEntity` i a l'API nativa de Home Assistant.
- No s'importa ni es duplica cap codi de MQTT o Zigbee2MQTT.
- Els IDs d'entitat, dispositiu i ordre es mantenen en anglès independentment de l'idioma de la interfície.
- La interfície es tradueix a català, castellà i anglès.

## Qualitat i manteniment

- Unit tests i component tests separats.
- Cobertura combinada mínima del 95%.
- Validació independent de HACS i Hassfest.
- Prova diària de compatibilitat amb la versió estable més recent de Home Assistant.
- README i aquest contracte s'han de mantenir coherents amb el comportament publicat.
