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
      if (!container) return; // visitor has already voted; no buttons shown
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

// ===== Voter Details: check the form before a vote is sent =====
function readVoterDetails() {
  const form = document.getElementById("voter-form");
  const name = document.getElementById("voter-name");
  const age = document.getElementById("voter-age");
  const locality = document.getElementById("voter-locality");

  const fields = [
    [name, "Please enter your name."],
    [age, `Please enter a valid age (${age.min} or older).`],
    [locality, "Please enter your locality."]
  ];
  for (const [field, message] of fields) {
    field.value = field.value.trim();
    if (!field.checkValidity()) {
      showToast(message);
      field.focus();
      return null;
    }
  }
  return { name: name.value, age: age.value, locality: locality.value };
}

// ===== Enable / disable every party button =====
function setButtonsDisabled(disabled) {
  document.querySelectorAll("#party-container button")
    .forEach(b => { b.disabled = disabled; });
}

// ===== After a successful (or repeat) vote, replace the form with a message =====
function showVotedMessage(text) {
  const area = document.getElementById("voting-area");
  if (area) {
    area.innerHTML = "";
    const p = document.createElement("p");
    p.className = "voted-msg";
    p.textContent = text;
    area.appendChild(p);
  }
}

// ===== Two-step page: details first, then parties =====
let confirmedVoter = null; // set when "Proceed" succeeds

function showStep(step) {
  const details = document.getElementById("step-details");
  const voteStep = document.getElementById("step-vote");
  if (!details || !voteStep) return;
  details.hidden = step !== "details";
  voteStep.hidden = step !== "vote";
}

function setupSteps() {
  const form = document.getElementById("voter-form");
  if (!form) return; // visitor has already voted

  // "Proceed" (or pressing Enter in a field) checks the details first
  form.addEventListener("submit", event => {
    event.preventDefault();
    const voter = readVoterDetails();
    if (!voter) return; // a message is already shown and the field focused
    confirmedVoter = voter;
    document.getElementById("voter-greeting").textContent =
      `Voting as ${voter.name}, ${voter.age}, ${voter.locality}`;
    showStep("vote");
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  // "Edit my details" goes back to step 1 with the fields still filled in
  document.getElementById("back-btn").addEventListener("click", () => {
    confirmedVoter = null;
    showStep("details");
    document.getElementById("voter-name").focus();
  });
}

// ===== Handle Vote Submission =====
function castVote(party, button, detectedColor, fallbackColor) {
  const voter = confirmedVoter;
  if (!voter) {
    // Should not happen (buttons are hidden until Proceed), but be safe
    showStep("details");
    showToast("Please enter your details and press Proceed.");
    return;
  }

  if (!confirm(`Cast your vote for ${party}? You can vote only once.`)) return;

  // Choose color priority: detected → CSS → fallback → grey
  let color = detectedColor;
  if (!color) {
    const style = window.getComputedStyle(button);
    const cssColor = style.backgroundColor;
    color = cssColor || normalizeColor(fallbackColor) || "#cccccc";
  }

  // Block double clicks while the vote is being sent
  setButtonsDisabled(true);

  const body = new URLSearchParams({
    party: party,
    name: voter.name,
    age: voter.age,
    locality: voter.locality
  });

  fetch("/vote", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: body.toString()
  })
    .then(response =>
      // fetch() does not treat 4xx/5xx as failures, so check the status here
      response.json().catch(() => ({})).then(data => ({ status: response.status, ok: response.ok, data }))
    )
    .then(({ status, ok, data }) => {
      if (ok) {
        showToast("Vote recorded!");
        launchConfetti(color);
        showVotedMessage(`Thank you, ${voter.name}! Your vote for ${party} has been recorded.`);
      } else if (status === 409) {
        showVotedMessage(data.error || "You have already voted. Thank you!");
      } else {
        showToast(data.error || "Vote failed. Please try again.");
        setButtonsDisabled(false);
      }
    })
    .catch(error => {
      console.error("Error recording vote:", error);
      showToast("Vote failed. Please check your connection.");
      setButtonsDisabled(false);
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
window.addEventListener("DOMContentLoaded", () => {
  setupSteps();
  loadParties();
});
