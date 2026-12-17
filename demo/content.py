"""What the demo teaches: written from scratch for it, nothing taken from anyone's collection.

A part is (text, language) or (text, language, said): `text` is shown, `said` is what the voice reads
when that differs (a formula, a handle). The first language of a card side is the voice that reads it.
"""

HANDLE = "N0tAScooby"                      # as on GitHub
REPO = "https://github.com/N0tAScooby/HandsOff-Anki"
PROFILE = "https://github.com/N0tAScooby"

# Deck names, nested. Counts, order and ids are worked out by the shim from the cards.
DECKS = [
    "Spanish", "Spanish::Basics", "Spanish::Basics::Greetings", "Spanish::Basics::Around the house",
    "Spanish::Food and drink",
    "Cockney rhyming slang", "Cockney rhyming slang::Classics", "Cockney rhyming slang::Everyday",
    "Why GobSmart is smart",
    "About",
]

CARDS = []


def card(deck, question, answer, example=None, explain=()):
    """Parts are tuples; a bare (text, lang) string pair is enough for most cards."""
    CARDS.append({"deck": deck, "q": [question], "a": [answer], "ex": [example] if example else [],
                  "explain": list(explain)})


def es(deck, spanish, english, explain=(), reverse=False):
    """A vocabulary card: words, never sentences. Spanish read by the Spanish voice, English by the English one."""
    if reverse:
        card(deck, (english, "en"), (spanish, "es"), explain=explain)
    else:
        card(deck, (spanish, "es"), (english, "en"), explain=explain)


# --- Spanish ---------------------------------------------------------------------------------------
G = "Spanish::Basics::Greetings"
es(G, "hola", "hello")
es(G, "buenos días", "good morning", explain=[
    "Buenos días is used until around lunchtime. In the afternoon you switch to buenas tardes, and after dark to buenas noches."])
es(G, "gracias", "thank you", reverse=True, explain=[
    "Add muchas for emphasis: muchas gracias is thank you very much."])
es(G, "por favor", "please")
es(G, "adiós", "goodbye", reverse=True)
es(G, "de nada", "you're welcome", explain=[
    "De nada is literally of nothing, which is the same idea as English it's nothing."])
es(G, "lo siento", "I'm sorry")
es(G, "buenas noches", "good night", reverse=True)

H = "Spanish::Basics::Around the house"
es(H, "la casa", "the house")
es(H, "la cocina", "the kitchen", explain=[
    "La cocina is the kitchen, and also the word for cooking or cuisine. Cocinar is the verb, to cook."])
es(H, "la ventana", "the window", reverse=True)
es(H, "la puerta", "the door")
es(H, "la escalera", "the stairs", reverse=True)
es(H, "la lavadora", "the washing machine", explain=[
    "Lavadora comes from lavar, to wash. The dishwasher is the lavavajillas, which is lavar plus vajillas, the dishes."])
es(H, "el fregadero", "the sink")
es(H, "la mesa", "the table", reverse=True)

F = "Spanish::Food and drink"
es(F, "el pan", "bread")
es(F, "el agua", "water", explain=[
    "Agua is a feminine word, even though it takes el. Before a stressed a, the singular noun takes el: el agua fría, but las aguas frías in the plural."])
es(F, "la leche", "milk", reverse=True)
es(F, "el queso", "cheese")
es(F, "la manzana", "the apple")
es(F, "la pera", "the pear", reverse=True)
es(F, "el té", "tea")
es(F, "el huevo", "the egg", reverse=True)

# --- Cockney rhyming slang -------------------------------------------------------------------------
RULE = ("Rhyming slang swaps a word for a phrase that rhymes with it, and then usually drops the rhyming word. "
        "That is why Cockney speakers say a butcher's, not a butcher's hook.")
C = "Cockney rhyming slang::Classics"


def slang(deck, phrase, meaning, example=None, explain=()):
    card(deck, (phrase, "en"), (meaning, "en"), example=(example, "en") if example else None, explain=explain)


slang(C, "Apples and pears", "Stairs", "Up the apples and pears to bed.", [
    "Pears rhymes with stairs. Cockney is the speech of London's East End, traditionally of people born within the sound of the Bow Bells.",
    RULE])
slang(C, "Dog and bone", "Phone", "Give us a ring on the dog.", [
    "Bone rhymes with phone. Most people just say the dog: pass me the dog, I'll ring her."])
slang(C, "Trouble and strife", "Wife", None, [
    "Strife rhymes with wife. It is probably the best known of them all."])
slang(C, "Loaf of bread", "Head", "Use your loaf, mate.", [
    "Bread rhymes with head. The of bread is dropped, which leaves just loaf, as in use your loaf. That is also where GobSmart's slogan comes from.",
    RULE])
slang(C, "Butcher's hook", "A look", "Have a butcher's at this.", [
    "Hook rhymes with look. Dropped down, it is have a butcher's, which sounds nothing like a look until you know the trick."])
slang(C, "Plates of meat", "Feet", None, [
    "Meat rhymes with feet. Usually it is shortened to plates, as in my plates are killing me."])
slang(C, "Barnet Fair", "Hair", "Mind my barnet, I just had it cut.", [
    "Barnet Fair was a long running fair in Barnet, north London. Barnet is short for it, and it rhymes with hair."])
slang(C, "Adam and Eve", "Believe", "Would you Adam and Eve it?", [
    "Eve rhymes with believe. Would you Adam and Eve it is the classic way to say can you believe it."])
slang(C, "Brown bread", "Dead", None, [
    "Bread rhymes with dead. People say he is brown bread, and the rhyme does the work of softening it."])
slang(C, "China plate", "Mate", "Alright, me old china?", [
    "China plate rhymes with mate, and the plate is dropped. So my old china means my old mate."])

E = "Cockney rhyming slang::Everyday"
slang(E, "Rosie Lee", "Tea", "Put the kettle on for a cup of Rosie.", [
    "Lee rhymes with tea. Rosie Lee is a name, which makes it easy to remember and fun to say in full."])
slang(E, "Cream crackered", "Knackered", "I'm cream crackered after that.", [
    "Knackered means worn out. Cream crackered is a cream cracker biscuit, which sounds like it."])
slang(E, "Pork pies", "Lies", "Stop telling porkies.", [
    "Pork pies rhymes with lies. Porkies is the shortened form, usually plural."])
slang(E, "Whistle and flute", "Suit", None, [
    "Flute rhymes with suit. Dropped down to a whistle, it is what a Londoner calls their best suit."])
slang(E, "Ruby Murray", "Curry", "Fancy a Ruby tonight?", [
    "Ruby Murray was a popular singer in the nineteen fifties. Her name rhymes with curry, and it stuck."])
slang(E, "Boat race", "Face", None, [
    "The Boat Race is the famous rowing race between Oxford and Cambridge on the Thames. Race rhymes with face."])
slang(E, "Mince pies", "Eyes", None, [
    "Pies rhymes with eyes. Mince pies are a Christmas treat in Britain, and in slang they are your eyes."])
slang(E, "Hampstead Heath", "Teeth", "Brush your Hampsteads.", [
    "Hampstead Heath is a large park in north London. Heath rhymes with teeth, and Hampsteads is the short form."])
slang(E, "Jam jar", "Car", "Park the jam jar round the corner.", [
    "Jar rhymes with car. You can say it in full, as in park the jam jar round the corner."])
slang(E, "Tea leaf", "Thief", "Watch out, there's a tea leaf about.", [
    "Leaf rhymes with thief. A tea leaf is simply a thief, with no tea involved."])
slang(E, "Scooby Doo", "Clue", "I haven't got a Scooby.", [
    "Scooby Doo is the cartoon dog, and it rhymes with clue. I haven't got a Scooby means I have no idea.",
    "Newer slang like this shows the habit is still alive. People keep making up new ones, often from famous names."])

# --- Why GobSmart is smart -------------------------------------------------------------------------
W = "Why GobSmart is smart"
card(W, ("Your hands are in the washing up. How do you rate a card?", "en"),
     ("You say Command good. Or again, hard, easy. Nothing to tap.", "en",
      "You say: Command, good. Or again, hard, or easy. Nothing to tap."),
     explain=["GobSmart listens for the word command first, then one of its few commands. Anything said before the word command is ignored, so you can talk to someone and carry on."])
card(W, ("Where do your reviews end up?", "en"),
     ("In your real Anki account. GobSmart syncs with AnkiWeb.", "en"),
     explain=["A review by voice is written to your collection like any other. Your streak, your intervals and your heatmap in Anki stay right."])
card(W, ("What does local mean in GobSmart?", "en"),
     ("The AI models can run on your own machine: speech, rewriting and explanations.", "en"),
     explain=["Local only describes the models. Your cards are not a detached copy: the collection syncs with AnkiWeb as usual."])
card(W, ("Which cards does it skip?", "en"),
     ("Cards that need a picture. In language decks it reads the words, not the example sentences.", "en"))
card(W, ("Which languages does it speak?", "en"),
     ("English and German on the screen, in spoken phrases and in voice commands. Cards can be German, English or Spanish.", "en"),
     explain=["The language of each deck is detected from a sample of its cards. You only set it by hand to correct a mistake."])
card(W, ("Einstein's most famous formula?", "en"),
     ("\\(E = mc^2\\)", "en", "E equals m c squared."),
     explain=["On the screen a formula is typeset. Out loud it is turned into words, so you hear E equals m c squared and not a string of symbols."])
card(W, ("What do you say to hear more about a card?", "en"),
     ("Command explain more. A language model writes an explanation, and every one is kept.", "en",
      "Command, explain more. A language model writes an explanation, and every one is kept."))
card(W, ("Why is it called GobSmart?", "en"),
     ("A gob is a mouth, and you use it to study. Use your loaf, mate.", "en"))
card(W, ("What keeps you coming back?", "en"),
     ("A daily goal, a streak and a review heatmap.", "en"))
card(W, ("Who can run it?", "en"),
     ("Anyone. It starts from docker compose and the licence is AGPL.", "en"))

# --- About -----------------------------------------------------------------------------------------
A = "About"
card(A, ("Who made GobSmart?", "en"), (f"{HANDLE} on GitHub.", "en", "Not a Scooby, on GitHub."))
card(A, ("What is this page?", "en"),
     ("A pretend GobSmart. The cards are made up, nothing is saved, and the voices were recorded in advance.", "en"),
     explain=["The audio was made on a laptop by the same local voices the app uses. Your clicks stand in for the voice commands that the real app listens for."])
card(A, ("Whose voices are these?", "en"),
     ("Pocket TTS from Kyutai, licensed CC BY 4.0, running on a laptop.", "en",
      "Pocket TTS from Kyutai, under a Creative Commons licence, running on a laptop."))
card(A, ("Where is the code?", "en"), ("On GitHub, in the HandsOff Anki repository.", "en"))
card(A, ("How do you try the real thing?", "en"),
     ("Copy the example settings file, then run docker compose up.", "en"))

# One voice per language is shown on the settings page, with a sample sentence each.
SAMPLE_LANGS = ["de", "es", "en"]
