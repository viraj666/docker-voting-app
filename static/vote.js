// ===== Utility: Detect Dominant Color from Logo (center-focused, skips transparent and near-white pixels) =====
function getDominantColor(imgElement) {
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  canvas.width = imgElement.naturalWidth;
  canvas.height = imgElement.naturalHeight;
  ctx.drawImage(imgElement, 0, 0);

  const startX = canvas.width * 0.25;
  const startY = canvas.height * 0.25;
  const width = canvas.width * 0.5;
  const height = canvas.height * 0.5;

  const imageData = ctx.getImageData(startX, startY, width, height);
  const data = imageData.data;

  const colorCount = {};
  for (let i = 0; i < data.length; i += 4) {
    const r = data[i], g = data[i + 1], b = data[i + 2], a = data[i + 3];
    if (a === 0) continue; // skip transparent
    if (r > 240 && g > 240 && b > 240) continue; // skip near-white

    const rgb = `${r},${g},${b}`;
    colorCount[rgb] = (colorCount[rgb] || 0) + 1;
  }

  const dominant = Object.entries(colorCount).sort((a, b) => b[1] - a[1])[0];
  return dominant ? `rgb(${dominant[0]})` : null; // return null if detection fails
}

// ===== Utility: Normalize color names or hex to valid CSS color =====
function normalizeColor(colorName) {
  if (!colorName) return null;
  const temp = document.createElement("div");
  temp.style.color = colorName;
  document.body.appendChild(temp);
  const computed = window.getComputedStyle(temp).color; // e.g. "rgb(255, 0, 0)"
  document.body.removeChild(temp);
  return computed;
}

// ===== Load Parties Dynamically from parties.json =====
function loadParties() {
  fetch("/static/parties.json")
    .then(response => response.json())
    .then(parties => {
      const container = document.getElementById("party-container");
      container.innerHTML = "";

      parties.forEach(party => {
        const partyDiv = document.createElement("div");
        partyDiv.className = "party";

        const logo = document.createElement("img");
        logo.src = `/static/${party.image}`;
        logo.alt = party.name;

        const button = document.createElement("button");
        button.type = "button";
        button.className = party.class;
        button.textContent = party.name;

        // ✅ Assign color from parties.json (name or hex)
        if (party.color) {
          const normalized = normalizeColor(party.color);
          button.style.backgroundColor = normalized;
        }

        logo.onload = () => {
          let dominantColor;
          try {
            dominantColor = getDominantColor(logo);
          } catch {
            dominantColor = null;
            console.warn(`Color detection failed for ${party.name}`);
          }
          button.onclick = () =>
            castVote(party.name, button, dominantColor, party.color);
        };

        logo.onerror = () => {
          console.warn(`Logo missing for ${party.name}`);
          button.onclick = () =>
            castVote(party.name, button, null, party.color);
        };

        partyDiv.appendChild(logo);
        partyDiv.appendChild(button);
        container.appendChild(partyDiv);
      });
    })
    .catch(err => console.error("Failed to load parties:", err));
}

// ===== Handle Vote Submission =====
function castVote(party, button, detectedColor, fallbackColor) {
  // Choose color priority: detected → CSS → fallback → grey
  let color = detectedColor;
  if (!color) {
    const style = window.getComputedStyle(button);
    const cssColor = style.backgroundColor;
    color = cssColor || normalizeColor(fallbackColor) || "#cccccc";
  }

  fetch("/vote", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: "party=" + encodeURIComponent(party)
  })
    .then(response =>
      // fetch() does not treat 4xx/5xx as failures, so check the status here
      response.json().catch(() => ({})).then(data => ({ ok: response.ok, data }))
    )
    .then(({ ok, data }) => {
      if (ok) {
        showToast("Vote recorded!");
        launchConfetti(color);
      } else {
        showToast(data.error || "Vote failed. Please try again.");
      }
    })
    .catch(error => {
      console.error("Error recording vote:", error);
      showToast("Vote failed. Please check your connection.");
    });
}

// ===== Toast Notification =====
function showToast(message) {
  const toast = document.getElementById("toast");
  if (toast) {
    toast.textContent = message;
    toast.classList.add("show");
    setTimeout(() => toast.classList.remove("show"), 2000);
  }
}

// ===== Confetti Celebration =====
function launchConfetti(color) {
  confetti({
    particleCount: 100,
    spread: 70,
    origin: { y: 0.6 },
    colors: [color]
  });
}

// ===== Initialize on Page Load =====
window.addEventListener("DOMContentLoaded", loadParties);
