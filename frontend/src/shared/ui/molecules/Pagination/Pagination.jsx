import { MdChevronLeft, MdChevronRight } from "react-icons/md";
import styles from "./Pagination.module.css";

function buildPageNumbers(current, total) {
  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1);
  }
  const pages = [1];
  const left = Math.max(2, current - 1);
  const right = Math.min(total - 1, current + 1);

  if (left > 2) pages.push("ellipsis-left");
  for (let p = left; p <= right; p += 1) pages.push(p);
  if (right < total - 1) pages.push("ellipsis-right");
  pages.push(total);
  return pages;
}

/**
 * Molécula reutilizable de paginación con cápsula glass estilo PanelNavbar:
 * flechas de navegación y botones numerados con página activa en acid-lime.
 */
function Pagination({ page, totalPages, totalItems, pageSize, onPageChange }) {
  if (totalItems === 0) return null;

  const safePage = Math.min(Math.max(1, page), Math.max(1, totalPages));
  const start = (safePage - 1) * pageSize + 1;
  const end = Math.min(safePage * pageSize, totalItems);
  const pages = buildPageNumbers(safePage, totalPages);

  return (
    <div className={styles.bar}>
      <span className={styles.summary}>
        Mostrando <strong>{start}–{end}</strong> de <strong>{totalItems}</strong>
      </span>

      <nav className={styles.capsule} aria-label="Paginación">
        <button
          type="button"
          className={styles.arrow}
          aria-label="Página anterior"
          disabled={safePage <= 1}
          onClick={() => onPageChange(safePage - 1)}
        >
          <MdChevronLeft aria-hidden="true" />
        </button>

        {pages.map((item) =>
          typeof item === "number" ? (
            <button
              key={item}
              type="button"
              className={`${styles.pageBtn} ${item === safePage ? styles.pageBtnActive : ""}`}
              aria-label={`Página ${item}`}
              aria-current={item === safePage ? "page" : undefined}
              onClick={() => onPageChange(item)}
            >
              {item}
            </button>
          ) : (
            <span key={item} className={styles.ellipsis} aria-hidden="true">
              …
            </span>
          ),
        )}

        <button
          type="button"
          className={styles.arrow}
          aria-label="Página siguiente"
          disabled={safePage >= totalPages}
          onClick={() => onPageChange(safePage + 1)}
        >
          <MdChevronRight aria-hidden="true" />
        </button>
      </nav>
    </div>
  );
}

export default Pagination;
