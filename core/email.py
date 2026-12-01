import secrets
import smtplib
from email.message import EmailMessage

from app.core.config import settings

def generate_reset_code() -> str:
  """Gera um código numérico aleatório de 6 dígitos (ex.: '048291')."""
  return f"{secrets.randbelow(1_000_000):06d}"

def send_reset_code_email(to_email: str, code: str) -> None:
  """Envia o código de recuperação de senha via SMTP."""
  if not settings.SMTP_HOST:
    raise RuntimeError("SMTP_HOSY não configurado no ambiente.")
  
  msg = EmailMessage()
  msg["Subject"] = f"{settings.APP_NAME} - Código de recuperação de senha"
  msg["From"] = settings.EMAIL_FROM
  msg["To"] = to_email

  msg.set_content(
    f"Olá!\n\n"
        f"Você solicitou a recuperação de senha da sua conta no TREVO.\n"
        f"Seu código de verificação é: {code}\n\n"
        f"Este código é válido por {settings.RESET_CODE_EXPIRE_MINUTES} minutos.\n"
        f"Se você não fez essa solicitação, apenas ignore este e-mail."
  )

  msg.add_alternative(
    f"""\
        <html>
          <body style="font-family: Arial, sans-serif; color: #1f2937; background-color: #f9fafb; padding: 24px;">
            <div style="max-width: 480px; margin: 0 auto; background: #ffffff; border-radius: 12px; padding: 28px; border: 1px solid #e5e7eb;">
              <h2 style="color: #15803d; margin-top: 0;">TREVO — Recuperação de Senha</h2>
              <p>Olá! Recebemos uma solicitação para redefinir a senha da sua conta.</p>
              <p>Use o código abaixo no aplicativo para continuar:</p>
              <div style="margin: 24px 0; text-align: center;">
                <span style="display: inline-block; font-size: 28px; font-weight: bold; letter-spacing: 6px; color: #15803d; background: #f0fdf4; border: 1px dashed #16a34a; padding: 14px 24px; border-radius: 8px;">
                  {code}
                </span>
              </div>
              <p style="font-size: 14px; color: #4b5563;">
                Este código expira em <strong>{settings.RESET_CODE_EXPIRE_MINUTES} minutos</strong>.
              </p>
              <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 20px 0;" />
              <p style="font-size: 12px; color: #6b7280; margin-bottom: 0;">
                Se você não solicitou a troca de senha, pode ignorar este e-mail com segurança.
              </p>
            </div>
          </body>
        </html>
        """,
        subtype="html",
  )

  with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
    server.ehlo()
    server.starttls()
    server.ehlo()
    if settings.SMTP_USER and settings.SMTP_PASSWORD:
      server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
    server.send_message(msg)