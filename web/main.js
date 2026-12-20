import {admin} from "./admin.js"
import {study} from "./study.js"
import {review} from "./review.js"
import {showError} from "./shared.js"

const page = location.pathname.slice(1) || "admin"
const id = Number(new URLSearchParams(location.search).get("id")) || null
document.querySelector('nav a[href="/' + page + '"]').setAttribute("aria-current", "page")
const mount = {admin, study, review}[page]
mount(id).catch(showError)
