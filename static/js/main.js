// Secret 5-tap on SD Logo for Admin Login
(function () {
  const logo = document.getElementById("sdSecretLogo");
  if (!logo) return;
  let tapCount = 0;
  let tapTimer = null;
  logo.addEventListener("click", function (e) {
    tapCount++;
    clearTimeout(tapTimer);
    if (tapCount >= 5) {
      e.preventDefault();
      tapCount = 0;
      window.location.href = "/admin-login";
      return;
    }
    tapTimer = setTimeout(() => {
      if (tapCount === 1) {
        window.location.href = "/";
      }
      tapCount = 0;
    }, 450);
  });
})();

// Open Service with Open Count & Membership check
function openService(svcId, directUrl) {
  fetch(`/api/service-open/${svcId}`, { method: "POST" })
    .then(r => r.json())
    .then(data => {
      if (data.require_membership) {
        alert("यह सुविधा All-in-One Monthly ID सदस्यों के लिए है। कृपया पहले अपनी ID सक्रिय करें।");
        window.location.href = data.redirect_url || "/membership";
        return;
      }
      window.open(data.url || directUrl, "_blank", "noopener");
    })
    .catch(() => {
      window.open(directUrl, "_blank", "noopener");
    });
}

// Toggle Favorite
function toggleFav(svcId, btn) {
  fetch(`/api/toggle-fav/${svcId}`, { method: "POST" })
    .then(r => r.json())
    .then(data => {
      if (data.ok) {
        btn.classList.toggle("liked", data.liked);
        btn.textContent = data.liked ? "♥" : "♡";
      }
    });
}

// Smart Fuzzy & Synonym Search + Category Filter
function levenshtein(a, b) {
  if (a.length === 0) return b.length;
  if (b.length === 0) return a.length;
  const matrix = [];
  for (let i = 0; i <= b.length; i++) matrix[i] = [i];
  for (let j = 0; j <= a.length; j++) matrix[0][j] = j;
  for (let i = 1; i <= b.length; i++) {
    for (let j = 1; j <= a.length; j++) {
      if (b.charAt(i - 1) === a.charAt(j - 1)) {
        matrix[i][j] = matrix[i - 1][j - 1];
      } else {
        matrix[i][j] = Math.min(
          matrix[i - 1][j - 1] + 1,
          matrix[i][j - 1] + 1,
          matrix[i - 1][j] + 1
        );
      }
    }
  }
  return matrix[b.length][a.length];
}

function fuzzyMatch(query, targetText) {
  const q = query.toLowerCase().trim();
  if (!q) return true;
  const text = targetText.toLowerCase();
  if (text.includes(q)) return true;

  const qTokens = q.split(/\s+/);
  const tTokens = text.split(/[\s,()\-/]+/).filter(Boolean);

  return qTokens.every(qt => {
    if (text.includes(qt)) return true;
    if (qt.length < 2) return false;
    const maxDist = qt.length <= 3 ? 1 : 2;
    return tTokens.some(tt => {
      if (Math.abs(tt.length - qt.length) > maxDist) return false;
      return levenshtein(qt, tt) <= maxDist;
    });
  });
}

let activeCategory = "ALL";

function filterCategory(cat, btn) {
  activeCategory = cat;
  document.querySelectorAll(".cat-pill").forEach(p => p.classList.remove("active"));
  if (btn) btn.classList.add("active");
  applyServiceFilter();
}

function applyServiceFilter() {
  const input = document.getElementById("smartSearchInput");
  const query = input ? input.value.trim() : "";
  const cards = document.querySelectorAll("#allServicesGrid .service-card");
  let visibleCount = 0;

  cards.forEach(card => {
    const searchBlob = card.getAttribute("data-search") || "";
    const cat = card.getAttribute("data-cat") || "";
    const showHome = card.getAttribute("data-home") === "1";
    const showCat = card.getAttribute("data-incat") === "1";
    const showSearch = card.getAttribute("data-insearch") === "1";

    let visible = false;
    if (query.length > 0) {
      visible = showSearch && fuzzyMatch(query, searchBlob);
    } else if (activeCategory !== "ALL") {
      visible = showCat && (cat === activeCategory);
    } else {
      visible = showHome;
    }

    card.style.display = visible ? "flex" : "none";
    if (visible) visibleCount++;
  });

  const emptyNote = document.getElementById("noSearchResult");
  if (emptyNote) {
    emptyNote.style.display = visibleCount === 0 ? "block" : "none";
  }
}

// AI Modal Toggle & Chat
function toggleAiModal() {
  const m = document.getElementById("aiModal");
  if (!m) return;
  m.style.display = m.style.display === "block" ? "none" : "block";
}

function sendAiMessage() {
  const inp = document.getElementById("aiUserInput");
  const box = document.getElementById("aiMessagesBox");
  if (!inp || !box) return;
  const text = inp.value.trim();
  if (!text) return;

  const uDiv = document.createElement("div");
  uDiv.className = "ai-bubble user";
  uDiv.textContent = text;
  box.appendChild(uDiv);
  inp.value = "";
  box.scrollTop = box.scrollHeight;

  const bDiv = document.createElement("div");
  bDiv.className = "ai-bubble bot";
  bDiv.textContent = "सोच रहा हूँ...";
  box.appendChild(bDiv);

  fetch("/api/ai-chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: text })
  })
    .then(r => r.json())
    .then(data => {
      bDiv.textContent = data.reply || "कोई उत्तर नहीं मिला।";
      box.scrollTop = box.scrollHeight;
    })
    .catch(() => {
      bDiv.textContent = "नेटवर्क त्रुटि, कृपया पुनः प्रयास करें।";
    });
}
