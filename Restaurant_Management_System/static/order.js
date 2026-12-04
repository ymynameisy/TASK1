// Runs in the browser on the "Take order" page.
// The cart lives here until "Place order" sends it to Flask.

const cart = new Map(); // menu id -> { name, price, quantity }

const dishes = document.querySelectorAll(".dish");
const slipLines = document.querySelector("#slip-lines");
const placeButton = document.querySelector("#place-order");
const message = document.querySelector("#slip-message");

const rupees = (amount) =>
  "₹" + amount.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function changeQuantity(id, change) {
  const line = cart.get(id);
  line.quantity = Math.min(line.quantity + change, 99);
  if (line.quantity <= 0) cart.delete(id);
  drawSlip();
}

function makeButton(text, label, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = text;
  button.setAttribute("aria-label", label);
  button.addEventListener("click", onClick);
  return button;
}

// Redraw the whole order slip from the cart. Simple, and never out of date.
function drawSlip() {
  slipLines.replaceChildren();
  let total = 0;

  for (const [id, line] of cart) {
    total += line.price * line.quantity;

    const name = document.createElement("span");
    name.textContent = line.name;
    const quantity = document.createElement("b");
    quantity.textContent = line.quantity;
    const amount = document.createElement("span");
    amount.className = "num";
    amount.textContent = rupees(line.price * line.quantity);

    const row = document.createElement("li");
    row.append(
      name,
      makeButton("−", `Remove one ${line.name}`, () => changeQuantity(id, -1)),
      quantity,
      makeButton("+", `Add one ${line.name}`, () => changeQuantity(id, 1)),
      amount
    );
    slipLines.append(row);
  }

  for (const dish of dishes) {
    const badge = dish.querySelector(".dish-count");
    const line = cart.get(dish.dataset.id);
    badge.hidden = !line;
    badge.textContent = line ? line.quantity : "";
  }

  document.querySelector("#slip-total").textContent = rupees(total);
  document.querySelector("#slip-empty").hidden = cart.size > 0;
  placeButton.disabled = cart.size === 0;
}

// Click a dish: add it to the cart, or add one more.
for (const dish of dishes) {
  dish.addEventListener("click", () => {
    const { id, name, price } = dish.dataset;
    if (!cart.has(id)) cart.set(id, { name, price: Number(price), quantity: 0 });
    message.textContent = "";
    changeQuantity(id, 1);
  });
}

// Search: hide dishes that don't match, then hide categories left empty.
document.querySelector("#search").addEventListener("input", (event) => {
  const text = event.target.value.trim().toLowerCase();
  for (const dish of dishes) {
    dish.hidden = !dish.dataset.name.toLowerCase().includes(text);
  }
  for (const category of document.querySelectorAll(".category")) {
    category.hidden = !category.querySelector(".dish:not([hidden])");
  }
  document.querySelector("#no-match").hidden = Boolean(document.querySelector(".dish:not([hidden])"));
});

// Place order: send the cart to create_order() in app.py and wait for its answer.
placeButton.addEventListener("click", async () => {
  placeButton.disabled = true; // prevents a double click from ordering twice
  const items = [...cart].map(([id, line]) => ({ menu_id: Number(id), quantity: line.quantity }));

  try {
    const response = await fetch("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ customer_id: document.querySelector("#customer").value, items }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);

    cart.clear();
    document.querySelector("#customer").value = "";
    const link = document.createElement("a");
    link.href = result.bill_url;
    link.textContent = "View bill";
    message.className = "";
    message.replaceChildren(`Order ${result.order_id} sent to the kitchen. `, link);
  } catch (error) {
    message.className = "error-text";
    message.textContent = `Order not placed. ${error.message}`;
  }
  drawSlip();
});
