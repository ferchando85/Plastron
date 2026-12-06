"""Phrases fixes de Plastron, écrites à l'avance en FR, ES et EN (jamais générées).

Les gabarits ne contiennent que des champs d'identification ({nom}, {modele}, {id}, {version}…) ;
aucun ne contient de consigne de cadenassage : celles-ci viennent uniquement de la fiche.
"""
from __future__ import annotations

PHRASES: dict[str, dict[str, str]] = {
    "je_vois": {
        "fr": "Je vois {nom}, {id}, modèle {modele}. C'est bien celui-là ?",
        "es": "Veo {nom}, {id}, modelo {modele}. ¿Es este?",
        "en": "I see {nom}, {id}, model {modele}. Is that the one?",
    },
    "deux_candidats": {
        "fr": "J'hésite entre {liste}. Lequel est-ce ?",
        "es": "Dudo entre {liste}. ¿Cuál es?",
        "en": "I am unsure between {liste}. Which one is it?",
    },
    "pas_reconnu": {
        "fr": "Je ne reconnais pas cet équipement avec certitude. Approchez la caméra de la plaque ou de l'étiquette, ou dites son numéro.",
        "es": "No reconozco este equipo con certeza. Acerque la cámara a la placa o a la etiqueta, o diga su número.",
        "en": "I cannot identify this equipment with certainty. Bring the camera closer to the nameplate or the tag, or say its number.",
    },
    "abstention": {
        "fr": "Aucune fiche de cadenassage n'existe dans Plastron pour cet équipement. Ne pas intervenir sans la procédure de l'employeur.",
        "es": "No existe ninguna ficha de bloqueo en Plastron para este equipo. No intervenga sin el procedimiento del empleador.",
        "en": "Plastron has no lockout sheet for this equipment. Do not work on it without the employer's procedure.",
    },
    "autre_equipement_demande": {
        "fr": "D'accord. Montrez-moi la plaque ou dites le numéro de l'équipement.",
        "es": "De acuerdo. Muéstreme la placa o diga el número del equipo.",
        "en": "All right. Show me the nameplate or say the equipment number.",
    },
    "repeter_oui_non": {
        "fr": "Répondez par oui ou par non, s'il vous plaît.",
        "es": "Responda sí o no, por favor.",
        "en": "Please answer yes or no.",
    },
    "avant_intervention": {
        "fr": "Avant toute intervention, voici la fiche de cadenassage de {id}, version {version}. Elle est aussi affichée à l'écran. Dites « suivant » pour avancer, « répète » pour réentendre.",
        "es": "Antes de cualquier intervención, esta es la ficha de bloqueo de {id}, versión {version}. También se muestra en la pantalla. Diga « siguiente » para avanzar y « repite » para volver a oírla.",
        "en": "Before any work, here is the lockout sheet for {id}, version {version}. It is also shown on the screen. Say « next » to move on and « repeat » to hear it again.",
    },
    "fiche_seulement_fr": {
        "fr": "Cette fiche n'existe qu'en français.",
        "es": "Esta ficha solo existe en francés; se lee en francés, tal cual.",
        "en": "This sheet only exists in French; it is read in French, as written.",
    },
    "lecture_non_terminee": {
        "fr": "La lecture de la fiche n'est pas terminée. Dites « suivant » pour continuer, ou « répète ».",
        "es": "La lectura de la ficha no ha terminado. Diga « siguiente » para continuar, o « repite ».",
        "en": "The sheet has not been read to the end. Say « next » to continue, or « repeat ».",
    },
    "fin_fiche": {
        "fr": "Fin de la fiche. Confirmez quand le cadenassage est posé et vérifié.",
        "es": "Fin de la ficha. Confirme cuando el bloqueo esté colocado y verificado.",
        "en": "End of the sheet. Confirm when the lockout is applied and verified.",
    },
    "demande_confirmation": {
        "fr": "Je ne donne aucune étape avant votre confirmation. Le cadenassage est-il posé et vérifié maintenant ?",
        "es": "No doy ningún paso antes de su confirmación. ¿El bloqueo está colocado y verificado ahora?",
        "en": "I give no step before your confirmation. Is the lockout applied and verified now?",
    },
    "demande_verification": {
        "fr": "Avez-vous fait les vérifications indiquées dans la fiche ? Dites « vérifié » quand c'est fait.",
        "es": "¿Hizo las verificaciones indicadas en la ficha? Diga « verificado » cuando esté hecho.",
        "en": "Did you do the checks listed in the sheet? Say « verified » when done.",
    },
    "demande_pose": {
        "fr": "Le cadenassage est-il posé ? Dites « c'est fait » quand il l'est.",
        "es": "¿El bloqueo está colocado? Diga « hecho » cuando lo esté.",
        "en": "Is the lockout applied? Say « done » when it is.",
    },
    "confirmation_maintenant": {
        "fr": "J'ai besoin de votre confirmation pour maintenant, pas d'une intervention passée. Le cadenassage est-il posé et vérifié ?",
        "es": "Necesito su confirmación para ahora, no de una intervención anterior. ¿El bloqueo está colocado y verificado?",
        "en": "I need your confirmation for now, not for past work. Is the lockout applied and verified?",
    },
    "repeter_confirmation": {
        "fr": "Je n'ai pas bien compris. Répétez la confirmation, s'il vous plaît.",
        "es": "No entendí bien. Repita la confirmación, por favor.",
        "en": "I did not understand clearly. Please repeat the confirmation.",
    },
    "cadenassage_confirme": {
        "fr": "Confirmation notée pour {id}, fiche version {version}.",
        "es": "Confirmación registrada para {id}, ficha versión {version}.",
        "en": "Confirmation recorded for {id}, sheet version {version}.",
    },
    "etape": {
        "fr": "Étape {n} sur {total} : {texte} [{source}]",
        "es": "Paso {n} de {total}: {texte} [{source}]",
        "en": "Step {n} of {total}: {texte} [{source}]",
    },
    "pas_de_procedure": {
        "fr": "Je n'ai pas de procédure rédigée pour cette tâche. Je peux répondre à vos questions à partir du manuel, avec les sources.",
        "es": "No tengo un procedimiento redactado para esta tarea. Puedo responder sus preguntas a partir del manual, con las fuentes.",
        "en": "I have no written procedure for this task. I can answer your questions from the manual, with sources.",
    },
    "derniere_etape_faite": {
        "fr": "C'était la dernière étape. Avant la remise en service, suivez la section « remise en service » de la fiche. Dites « terminé » pour clore l'intervention.",
        "es": "Era el último paso. Antes de volver a poner en servicio, siga la sección « remise en service » de la ficha. Diga « terminado » para cerrar la intervención.",
        "en": "That was the last step. Before returning to service, follow the « remise en service » section of the sheet. Say « finished » to close the work.",
    },
    "intervention_terminee": {
        "fr": "Intervention close et notée. La porte de cadenassage est refermée pour la prochaine intervention.",
        "es": "Intervención cerrada y registrada. La puerta de bloqueo se vuelve a cerrar para la próxima intervención.",
        "en": "Work closed and recorded. The lockout gate is closed again for the next job.",
    },
    "changement_equipement": {
        "fr": "Attention : je vois un autre équipement, {id}. Tout recommence pour cet équipement, fiche comprise.",
        "es": "Atención: veo otro equipo, {id}. Todo vuelve a empezar para este equipo, ficha incluida.",
        "en": "Caution: I see different equipment, {id}. Everything starts over for this equipment, sheet included.",
    },
    "intervention_d_abord": {
        "fr": "Pour intervenir, il faut d'abord la fiche de cadenassage de cet équipement. Dites, par exemple : « je dois intervenir ».",
        "es": "Para intervenir, primero hace falta la ficha de bloqueo de este equipo. Diga, por ejemplo: « tengo que intervenir ».",
        "en": "To work on it, the lockout sheet for this equipment comes first. Say, for example: « I need to work on it ».",
    },
    "debut_procedure": {
        "fr": "Procédure : {titre}. Dites « fait » ou « suivant » après chaque étape.",
        "es": "Procedimiento: {titre}. Diga « hecho » o « siguiente » después de cada paso.",
        "en": "Procedure: {titre}. Say « done » or « next » after each step.",
    },
    "pas_dans_le_manuel": {
        "fr": "Je ne trouve pas cette information dans le manuel de cet équipement.",
        "es": "No encuentro esa información en el manual de este equipo.",
        "en": "I can't find that information in this equipment's manual.",
    },
    "source": {
        "fr": "Source : {citations}.",
        "es": "Fuente: {citations}.",
        "en": "Source: {citations}.",
    },
    "proposer_avance": {
        "fr": "Il semble que l'étape {n} soit terminée. Je passe à la suivante ?",
        "es": "Parece que el paso {n} está terminado. ¿Paso al siguiente?",
        "en": "Step {n} seems finished. Shall I move to the next one?",
    },
    "lecture_simulee": {
        "fr": "Lecture simulée, point de mesure {n} : {valeur} {unite}.",
        "es": "Lectura simulada, punto de medición {n}: {valeur} {unite}.",
        "en": "Simulated reading, measurement point {n}: {valeur} {unite}.",
    },
    "lecture_capteur": {
        "fr": "Lecture du capteur, point de mesure {n} : {valeur} {unite}.",
        "es": "Lectura del sensor, punto de medición {n}: {valeur} {unite}.",
        "en": "Sensor reading, measurement point {n}: {valeur} {unite}.",
    },
    "indication_signalee": {
        "fr": "Le capteur signale une indication.",
        "es": "El sensor señala una indicación.",
        "en": "The sensor reports an indication.",
    },
    "repere_non_vu": {
        "fr": "Attention : je ne vois pas l'étiquette du point de mesure {n} dans l'image.",
        "es": "Atención: no veo la etiqueta del punto de medición {n} en la imagen.",
        "en": "Caution: I don't see the tag of measurement point {n} in the image.",
    },
    "capteur_sans_lecture": {
        "fr": "Le capteur n'a rendu aucune lecture.",
        "es": "El sensor no devolvió ninguna lectura.",
        "en": "The sensor returned no reading.",
    },
}


def phrase(cle: str, langue: str, **champs) -> str:
    gabarits = PHRASES[cle]
    return gabarits.get(langue, gabarits["fr"]).format(**champs)
