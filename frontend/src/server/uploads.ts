import "server-only";

export const sobrecargaMultipart = 64 * 1024;

export function limiteUpload() {
  const configurado = process.env.MAX_UPLOAD_SIZE_BYTES ?? "10485760";
  const bytes = Number(configurado);
  if (!/^[0-9]{1,16}$/.test(configurado) ||
      !Number.isSafeInteger(bytes) || bytes < 1 || bytes > Number.MAX_SAFE_INTEGER - sobrecargaMultipart) {
    throw new Error("MAX_UPLOAD_SIZE_BYTES deve ser um inteiro positivo dentro do limite suportado.");
  }
  return bytes;
}
