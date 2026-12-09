// New event form: guess the category from the title and description while the
// organiser types (e.g. "party" -> Social, "meeting with officials" -> Academic).
// It only suggests: once the organiser picks a category themselves, we stop.

// Category name -> words that point to it. Whole words only, with -s/-es/-ing
// allowed, so "official" also matches "officials" but "art" does not match "artificial".
const CATEGORY_WORDS = {
  Social: ["party", "parties", "social", "meetup", "meet-up", "mixer", "picnic", "karaoke",
           "celebration", "hangout", "welcome", "games night", "dinner", "trip", "festival"],
  Academic: ["lecture", "seminar", "conference", "official", "dean", "rector", "ministry",
             "meeting", "research", "exam", "study", "masterclass", "debate", "thesis",
             "career", "guest speaker"],
  Tech: ["hackathon", "coding", "code", "programming", "python", "flask", "git", "ai",
         "robot", "website", "app", "software", "tech", "cyber", "data"],
  Sport: ["football", "match", "tournament", "league", "marathon", "basketball", "volleyball",
          "chess", "gym", "fitness", "sport", "running", "tennis", "game day"],
  Arts: ["photo", "photography", "art", "artist", "exhibition", "music", "concert", "dance", "theatre", "film",
         "drawing", "painting", "editing", "design", "poetry"],
};

// Returns the category with the most matching words, or null if nothing matches.
function guessCategory(text) {
  text = text.toLowerCase();
  let best = null;
  let bestScore = 0;
  for (const [category, words] of Object.entries(CATEGORY_WORDS)) {
    const score = words.filter((w) => new RegExp("\\b" + w + "(s|es|ing)?\\b").test(text)).length;
    if (score > bestScore) {
      best = category;
      bestScore = score;
    }
  }
  return best;
}

const eventForm = document.querySelector("form[data-suggest-category]");
if (eventForm) {
  const title = eventForm.querySelector('[name="title"]');
  const description = eventForm.querySelector('[name="description"]');
  const select = eventForm.querySelector('[name="category_id"]');

  const hint = document.createElement("div");
  hint.className = "form-text";
  hint.setAttribute("aria-live", "polite");
  select.after(hint);

  let pickedByHand = false;
  select.addEventListener("change", () => {
    pickedByHand = true;          // only fires when the user changes it, not our code
    hint.textContent = "";
  });

  const suggest = () => {
    if (pickedByHand) return;
    const guess = guessCategory(title.value + " " + description.value);
    // Only use categories that exist in the list (an admin may have renamed some)
    const option = [...select.options].find((o) => o.text === guess);
    if (option) {
      select.value = option.value;
      hint.textContent = `Suggested: ${guess}. You can change it.`;
    }
  };
  title.addEventListener("input", suggest);
  description.addEventListener("input", suggest);
}
