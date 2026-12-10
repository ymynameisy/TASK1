// cart = { menuId: { name, price, qty } }
let cart = {};

const dishButtons = document.querySelectorAll(".dish");
const slipList = document.getElementById("slip-lines");
const placeBtn = document.getElementById("place-order");
const msg = document.getElementById("slip-message");
const customerSelect = document.getElementById("customer");

function formatPrice(amount) {
  return "₹" + amount.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function changeQty(id, change) {
  cart[id].qty = Math.min(cart[id].qty + change, 99);
  if (cart[id].qty <= 0) {
    delete cart[id];
  }
  renderSlip();
}

function smallButton(text, onClick) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.textContent = text;
  btn.addEventListener("click", onClick);
  return btn;
}

function renderSlip() {
  slipList.innerHTML = "";
  let total = 0;

  for (const id in cart) {
    const item = cart[id];
    const lineTotal = item.price * item.qty;
    total += lineTotal;

    const li = document.createElement("li");
    const name = document.createElement("span");
    name.textContent = item.name;
    const qty = document.createElement("b");
    qty.textContent = item.qty;
    const amount = document.createElement("span");
    amount.className = "num";
    amount.textContent = formatPrice(lineTotal);

    const minus = smallButton("−", () => changeQty(id, -1));
    minus.setAttribute("aria-label", "Remove one " + item.name);
    const plus = smallButton("+", () => changeQty(id, 1));
    plus.setAttribute("aria-label", "Add one " + item.name);

    li.append(name, minus, qty, plus, amount);
    slipList.append(li);
  }

  // little count badge on each dish
  dishButtons.forEach((btn) => {
    const badge = btn.querySelector(".dish-count");
    const item = cart[btn.dataset.id];
    badge.hidden = !item;
    badge.textContent = item ? item.qty : "";
  });

  const count = Object.keys(cart).length;
  document.getElementById("slip-total").textContent = formatPrice(total);
  document.getElementById("slip-empty").hidden = count > 0;
  placeBtn.disabled = count === 0;
}

dishButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    const id = btn.dataset.id;
    if (!cart[id]) {
      cart[id] = { name: btn.dataset.name, price: Number(btn.dataset.price), qty: 0 };
    }
    msg.textContent = "";
    changeQty(id, 1);
  });
});

document.getElementById("search").addEventListener("input", (e) => {
  const text = e.target.value.trim().toLowerCase();
  dishButtons.forEach((btn) => {
    btn.hidden = !btn.dataset.name.toLowerCase().includes(text);
  });
  document.querySelectorAll(".category").forEach((section) => {
    section.hidden = !section.querySelector(".dish:not([hidden])");
  });
  document.getElementById("no-match").hidden = !!document.querySelector(".dish:not([hidden])");
});

placeBtn.addEventListener("click", async () => {
  placeBtn.disabled = true; // stop double clicks

  const items = [];
  for (const id in cart) {
    items.push({ menu_id: Number(id), quantity: cart[id].qty });
  }

  try {
    const res = await fetch("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ customer_id: customerSelect.value, items: items }),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error);
    }

    cart = {};
    customerSelect.value = "";
    const link = document.createElement("a");
    link.href = data.bill_url;
    link.textContent = "View bill";
    msg.className = "";
    msg.replaceChildren("Order " + data.order_id + " sent to the kitchen. ", link);
  } catch (err) {
    msg.className = "error-text";
    msg.textContent = "Order not placed. " + err.message;
  }
  renderSlip();
});
