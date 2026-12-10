(function () {
  document.documentElement.classList.add("js");

  const sport = document.querySelector('select[name="sport_id"]');
  const category = document.querySelector('select[name="category_id"]');
  const ruleset = document.querySelector('select[name="ruleset_id"]');
  if (!sport || !category || !ruleset) return;

  function filterSelect(select) {
    const sportName = sport.options[sport.selectedIndex]?.text.trim() || "";
    let currentStillValid = !select.value;
    for (const option of select.options) {
      if (!option.value) continue;
      const matches =
        Boolean(sportName) && option.text.trim().startsWith(`${sportName} —`);
      option.hidden = !matches;
      option.disabled = !matches;
      if (matches && option.value === select.value) currentStillValid = true;
    }
    if (!currentStillValid) select.value = "";
  }

  function applySportFilter() {
    filterSelect(category);
    filterSelect(ruleset);
  }

  sport.addEventListener("change", applySportFilter);
  applySportFilter();
})();
