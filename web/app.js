const USERS_API = window.ECOMMERCE_CONFIG?.usersApi || "http://localhost:8001";
const PRODUCTS_API = window.ECOMMERCE_CONFIG?.productsApi || "http://localhost:8002";
const SALES_API = window.ECOMMERCE_CONFIG?.salesApi || "http://localhost:8003";

const productsNode = document.querySelector("#products");
const cartNode = document.querySelector("#cart");
const cartEmptyNode = document.querySelector("#cart-empty");
const catalogMessage = document.querySelector("#catalog-message");
const checkoutMessage = document.querySelector("#checkout-message");
const loginMessage = document.querySelector("#login-message");
const registerMessage = document.querySelector("#register-message");
const accessPanel = document.querySelector("#access-panel");
const shopNode = document.querySelector("#shop");
const cart = new Map();
let productsById = new Map();
let accessToken = null;
let userId = null;
let expiryTimer = null;

function showMessage(node, message, kind = "") {
  node.textContent = message;
  node.className = `message ${kind}`.trim();
}

function money(value) {
  return new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" }).format(Number(value));
}

function setAccessMode(mode, message = "") {
  const registering = mode === "register";
  document.querySelector("#login-form").hidden = registering;
  document.querySelector("#register-form").hidden = !registering;
  document.querySelector("#show-login").setAttribute("aria-pressed", String(!registering));
  document.querySelector("#show-register").setAttribute("aria-pressed", String(registering));
  document.querySelector("#show-login").classList.toggle("secondary", registering);
  document.querySelector("#show-register").classList.toggle("secondary", !registering);
  showMessage(loginMessage, registering ? "" : message, message ? "success" : "");
  showMessage(registerMessage, registering ? message : "", registering && message ? "success" : "");
}

async function loadProducts() {
  showMessage(catalogMessage, "Cargando productos…");
  productsNode.replaceChildren();
  try {
    const response = await fetch(`${PRODUCTS_API}/productos`);
    if (!response.ok) throw new Error(`Productos respondió con HTTP ${response.status}.`);
    const products = await response.json();
    productsById = new Map(products.map((product) => [product.id, product]));
    if (products.length === 0) {
      showMessage(catalogMessage, "Todavía no hay productos en el catálogo.");
      return;
    }
    showMessage(catalogMessage, "");
    for (const product of products) {
      const card = document.createElement("article");
      card.className = "product";
      const name = document.createElement("h3");
      name.textContent = product.nombre;
      const description = document.createElement("p");
      description.textContent = product.descripcion || product.categoria || "Producto disponible";
      const price = document.createElement("p");
      price.className = "price";
      price.textContent = money(product.precio);
      const add = document.createElement("button");
      add.type = "button";
      add.textContent = product.stock > 0 ? "Añadir al carrito" : "Sin stock";
      add.disabled = product.stock <= 0;
      add.addEventListener("click", () => addToCart(product.id));
      card.append(name, description, price, add);
      productsNode.append(card);
    }
  } catch (error) {
    showMessage(catalogMessage, `No se pudo cargar el catálogo: ${error.message}`, "error");
  }
}

function addToCart(id) {
  const current = cart.get(id) || 0;
  const product = productsById.get(id);
  if (!product || current >= product.stock) {
    showMessage(checkoutMessage, "El carrito no puede superar el stock disponible.", "error");
    return;
  }
  cart.set(id, current + 1);
  renderCart();
  showMessage(checkoutMessage, "");
}

function renderCart() {
  cartNode.replaceChildren();
  cartEmptyNode.hidden = cart.size > 0;
  for (const [id, quantity] of cart) {
    const product = productsById.get(id);
    if (!product) continue;
    const row = document.createElement("li");
    const label = document.createElement("span");
    label.textContent = `${product.nombre} × ${quantity} · ${money(Number(product.precio) * quantity)}`;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "Quitar";
    remove.setAttribute("aria-label", `Quitar ${product.nombre} del carrito`);
    remove.addEventListener("click", () => {
      cart.delete(id);
      renderCart();
    });
    row.append(label, remove);
    cartNode.append(row);
  }
  document.querySelector("#checkout").disabled = cart.size === 0 || !accessToken;
}

function enterShop(token, id, expiresIn) {
  accessToken = token;
  userId = id;
  accessPanel.hidden = true;
  shopNode.hidden = false;
  document.querySelector("#session-message").textContent = `Sesión iniciada para el usuario ${userId}.`;
  window.clearTimeout(expiryTimer);
  expiryTimer = window.setTimeout(() => logout("La sesión ha caducado. Inicia sesión de nuevo."), expiresIn * 1000);
  renderCart();
  loadProducts();
}

async function readApiError(response, service) {
  let result = {};
  try { result = await response.json(); } catch { /* respuesta sin JSON */ }
  let detail = result.detail;
  if (Array.isArray(detail)) detail = "Revisa los datos introducidos.";
  return detail || `${service} respondió con HTTP ${response.status}.`;
}

async function register(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const name = document.querySelector("#register-name");
  const email = document.querySelector("#register-email");
  const password = document.querySelector("#register-password");
  const confirmation = document.querySelector("#register-password-confirm");
  const button = document.querySelector("#register-button");
  if (password.value !== confirmation.value) {
    confirmation.setCustomValidity("Las contraseñas no coinciden.");
    confirmation.reportValidity();
    confirmation.setCustomValidity("");
    showMessage(registerMessage, "Las contraseñas no coinciden.", "error");
    return;
  }
  button.disabled = true;
  showMessage(registerMessage, "Creando la cuenta…");
  try {
    const response = await fetch(`${USERS_API}/usuarios`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nombre: name.value, email: email.value, password: password.value }),
    });
    if (!response.ok) throw new Error(await readApiError(response, "Usuarios"));
    const created = await response.json();
    form.reset();
    document.querySelector("#login-email").value = created.email || email.value;
    setAccessMode("login", "Cuenta creada. Inicia sesión con tu correo y contraseña.");
    document.querySelector("#login-password").focus();
  } catch (error) {
    showMessage(registerMessage, `No se pudo crear la cuenta: ${error.message}`, "error");
  } finally {
    button.disabled = false;
  }
}

async function login(event) {
  event.preventDefault();
  const button = document.querySelector("#login-button");
  button.disabled = true;
  showMessage(loginMessage, "Iniciando sesión…");
  try {
    const response = await fetch(`${USERS_API}/usuarios/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: document.querySelector("#login-email").value,
        password: document.querySelector("#login-password").value,
      }),
    });
    if (!response.ok) throw new Error(await readApiError(response, "Usuarios"));
    const result = await response.json();
    document.querySelector("#login-password").value = "";
    enterShop(result.access_token, result.usuario_id, Number(result.expires_in) || 1800);
  } catch (error) {
    showMessage(loginMessage, `No se pudo iniciar sesión: ${error.message}`, "error");
  } finally {
    button.disabled = false;
  }
}

async function checkout() {
  if (!accessToken || !userId) return;
  const button = document.querySelector("#checkout");
  button.disabled = true;
  showMessage(checkoutMessage, "Procesando la compra…");
  try {
    const response = await fetch(`${SALES_API}/ventas`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${accessToken}`,
      },
      body: JSON.stringify({
        usuario_id: userId,
        items: [...cart].map(([producto_id, cantidad]) => ({ producto_id, cantidad })),
      }),
    });
    if (response.status === 401) {
      logout("La sesión ha caducado. Inicia sesión de nuevo.");
      return;
    }
    if (!response.ok) throw new Error(await readApiError(response, "Ventas"));
    const result = await response.json();
    cart.clear();
    renderCart();
    showMessage(checkoutMessage, `Compra #${result.id} confirmada por ${money(result.total)}.`, "success");
    await loadProducts();
  } catch (error) {
    showMessage(checkoutMessage, `No se pudo confirmar la compra: ${error.message}`, "error");
  } finally {
    button.disabled = cart.size === 0 || !accessToken;
  }
}

function logout(message = "Has cerrado sesión.") {
  window.clearTimeout(expiryTimer);
  expiryTimer = null;
  accessToken = null;
  userId = null;
  cart.clear();
  productsById.clear();
  productsNode.replaceChildren();
  document.querySelector("#login-form").reset();
  document.querySelector("#register-form").reset();
  shopNode.hidden = true;
  accessPanel.hidden = false;
  setAccessMode("login", message);
  renderCart();
}

document.querySelector("#show-login").addEventListener("click", () => setAccessMode("login"));
document.querySelector("#show-register").addEventListener("click", () => setAccessMode("register"));
document.querySelector("#login-form").addEventListener("submit", login);
document.querySelector("#register-form").addEventListener("submit", register);
document.querySelector("#reload").addEventListener("click", loadProducts);
document.querySelector("#checkout").addEventListener("click", checkout);
document.querySelector("#logout").addEventListener("click", () => logout());
setAccessMode("login");
renderCart();
