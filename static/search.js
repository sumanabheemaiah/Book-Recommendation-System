(() => {
  const input = document.querySelector("#book-search");
  const results = document.querySelector("#search-results");
  const selected = document.querySelector("#selected-books");
  const form = document.querySelector("#similar-form");
  if (!input || !results || !selected || !form) return;

  let timer;
  const selectedItems = () => [...selected.querySelectorAll(".book-chip")].map(chip => ({
    isbn: chip.dataset.isbn,
    title: chip.querySelector("span").textContent
  }));

  function renderChip(book) {
    if (selected.querySelector(`[data-isbn="${CSS.escape(book.isbn)}"]`)) return;
    const chip = document.createElement("span");
    chip.className = "book-chip";
    chip.dataset.isbn = book.isbn;
    const title = document.createElement("span");
    title.textContent = `${book.title} · ${book.author}`;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.setAttribute("aria-label", "Remove book");
    remove.textContent = "×";
    const hidden = document.createElement("input");
    hidden.type = "hidden";
    hidden.name = "isbn";
    hidden.value = book.isbn;
    chip.append(title, remove, hidden);
    selected.append(chip);
  }

  function showResults(books) {
    results.replaceChildren();
    if (!books.length) {
      const empty = document.createElement("div");
      empty.className = "search-empty";
      empty.textContent = "No matching books";
      results.append(empty);
      results.classList.remove("d-none");
      return;
    }
    for (const book of books) {
      if (selectedItems().some(item => item.isbn === book.isbn)) continue;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "search-result";
      const title = document.createElement("strong");
      title.textContent = book.title;
      const author = document.createElement("small");
      author.textContent = book.author;
      button.append(title, author);
      button.addEventListener("click", () => {
        if (selectedItems().length >= 5) return;
        renderChip(book);
        input.value = "";
        results.classList.add("d-none");
        input.focus();
      });
      results.append(button);
    }
    results.classList.remove("d-none");
  }

  input.addEventListener("input", () => {
    clearTimeout(timer);
    const query = input.value.trim();
    if (query.length < 2) { results.classList.add("d-none"); return; }
    timer = setTimeout(async () => {
      try {
        const response = await fetch(`/api/book-search?q=${encodeURIComponent(query)}`);
        showResults(await response.json());
      } catch (_) {
        results.classList.add("d-none");
      }
    }, 160);
  });
  selected.addEventListener("click", event => {
    if (event.target.matches("button")) event.target.closest(".book-chip").remove();
  });
  document.addEventListener("click", event => {
    if (!event.target.closest(".search-box")) results.classList.add("d-none");
  });
  form.addEventListener("submit", event => {
    if (selectedItems().length === 0) {
      event.preventDefault();
      input.focus();
    }
  });

  document.querySelectorAll(".mode-tab").forEach(button => {
    button.addEventListener("click", () => {
      document.querySelectorAll(".mode-tab").forEach(tab => tab.classList.toggle("active", tab === button));
      document.querySelectorAll(".mode-content").forEach(panel => panel.classList.toggle("d-none", panel.id !== button.dataset.target));
    });
  });
})();
