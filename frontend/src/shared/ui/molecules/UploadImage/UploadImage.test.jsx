import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import UploadImage from "./UploadImage";

vi.mock("../../../hooks/useAuthImage", () => ({
  useAuthImage: (url) => url,
}));

afterEach(cleanup);

describe("UploadImage (SCRUM-140..142, 149, 150, 122)", () => {
  it("muestra dropzone punteado cuando no hay imagen y confirma tras subir un .jpg válido", async () => {
    const onUpload = vi.fn().mockResolvedValue(undefined);
    const { container } = render(<UploadImage alt="Plano Piso 1" onUpload={onUpload} />);

    expect(screen.getByRole("button", { name: /Subir foto Plano Piso 1/i })).toBeTruthy();

    const input = container.querySelector('input[type="file"]');
    const validFile = new File(["jpg-bytes"], "plano.jpg", { type: "image/jpeg" });
    fireEvent.change(input, { target: { files: [validFile] } });

    await waitFor(() => expect(onUpload).toHaveBeenCalledWith(validFile));
    expect(screen.getByRole("status").textContent).toMatch(/Imagen cargada correctamente/i);
  });

  it("muestra error inline claro si el archivo no es .jpg sin llamar onUpload", () => {
    const onUpload = vi.fn();
    const { container } = render(<UploadImage alt="Plano Piso 1" onUpload={onUpload} />);

    const input = container.querySelector('input[type="file"]');
    const badFile = new File(["png-bytes"], "plano.png", { type: "image/png" });
    fireEvent.change(input, { target: { files: [badFile] } });

    expect(onUpload).not.toHaveBeenCalled();
    expect(screen.getByRole("alert").textContent).toMatch(/\.jpg/i);
  });

  it("permite eliminar una imagen y pide confirmación en modal cuando hay advertencia de zonas marcadas", async () => {
    const onDelete = vi.fn().mockResolvedValue(undefined);
    render(
      <UploadImage
        imageUrl="/floors/1/floorplan"
        alt="Plano Piso 1"
        deleteLabel="Eliminar plano"
        onDelete={onDelete}
        confirmDeleteWarning="Al eliminar el plano se borrarán las zonas marcadas."
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Eliminar plano Plano Piso 1/i }));
    expect(screen.getByRole("dialog").textContent).toMatch(/se borrarán las zonas marcadas/i);
    expect(onDelete).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: /Confirmar y continuar/i }));
    await waitFor(() => expect(onDelete).toHaveBeenCalledTimes(1));
  });

  it("muestra modal de advertencia al reemplazar un plano con zonas marcadas", async () => {
    const onUpload = vi.fn().mockResolvedValue(undefined);
    const { container } = render(
      <UploadImage
        imageUrl="/floors/1/floorplan"
        alt="Plano Piso 1"
        onUpload={onUpload}
        confirmReplaceWarning="Reemplazar borrará las zonas marcadas."
      />,
    );

    const input = container.querySelector('input[type="file"]');
    const newFile = new File(["jpg2"], "nuevo.jpg", { type: "image/jpeg" });
    fireEvent.change(input, { target: { files: [newFile] } });

    expect(screen.getByRole("dialog").textContent).toMatch(/borrará las zonas marcadas/i);
    expect(onUpload).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: /Confirmar y continuar/i }));
    await waitFor(() => expect(onUpload).toHaveBeenCalledWith(newFile));
  });
});
