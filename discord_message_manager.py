"""Discord Message Manager

A small desktop app for sending one message to up to five explicitly selected
Discord text channels where the connected bot has permission to send messages.

The bot token is entered at runtime and is never written to disk.
"""

from __future__ import annotations

import asyncio
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Optional

try:
    import discord
except ImportError:
    discord = None  # type: ignore[assignment]

APP_TITLE = "Discord Message Manager"
MAX_CHANNELS_PER_SEND = 5
CHANNEL_DELAY_SECONDS = 3
SEND_COOLDOWN_SECONDS = 60
MAX_MESSAGE_LENGTH = 2000


class DiscordMessageManager:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("760x700")
        self.root.minsize(650, 600)

        self.client: Optional[discord.Client] = None if discord else None
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.bot_thread: Optional[threading.Thread] = None
        self.bot_future = None
        self.channel_rows: list[discord.TextChannel] = [] if discord else []
        self.last_send_at = 0.0
        self.sending = False
        self.closing = False

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        if discord is None:
            self._set_status("Не установлена библиотека discord.py", error=True)
            self.connect_button.configure(state="disabled")
            messagebox.showerror(
                "Не найдена библиотека",
                "Сначала установи зависимости командой:\n\npip install -r requirements.txt",
            )

    def _build_ui(self) -> None:
        self.root.configure(bg="#1e1f22")
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#1e1f22")
        style.configure("TLabel", background="#1e1f22", foreground="#f2f3f5")
        style.configure("Muted.TLabel", background="#1e1f22", foreground="#b5bac1")
        style.configure("TButton", padding=7)

        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="Discord Message Manager", font=("Segoe UI", 20, "bold")).pack(anchor="w")
        ttk.Label(
            outer,
            text="Отправляй сообщение в выбранные каналы серверов, где у бота есть доступ.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(4, 16))

        connection = ttk.LabelFrame(outer, text=" Подключение бота ", padding=12)
        connection.pack(fill="x", pady=(0, 12))
        connection.columnconfigure(0, weight=1)

        ttk.Label(connection, text="Bot Token:").grid(row=0, column=0, sticky="w")
        self.token_var = tk.StringVar()
        self.token_entry = ttk.Entry(connection, textvariable=self.token_var, show="•")
        self.token_entry.grid(row=1, column=0, sticky="ew", pady=(5, 0), padx=(0, 8))
        self.connect_button = ttk.Button(connection, text="Подключить", command=self.connect_bot)
        self.connect_button.grid(row=1, column=1, padx=(0, 6), pady=(5, 0))
        self.disconnect_button = ttk.Button(
            connection, text="Отключить", command=self.disconnect_bot, state="disabled"
        )
        self.disconnect_button.grid(row=1, column=2, pady=(5, 0))

        ttk.Label(
            connection,
            text="Используй токен Bot из Discord Developer Portal. Никогда не вставляй токен своего личного аккаунта.",
            style="Muted.TLabel",
            wraplength=680,
        ).grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))

        channels_box = ttk.LabelFrame(outer, text=" Каналы для отправки ", padding=12)
        channels_box.pack(fill="both", expand=True, pady=(0, 12))
        channels_box.columnconfigure(0, weight=1)
        channels_box.rowconfigure(1, weight=1)

        header = ttk.Frame(channels_box)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 7))
        ttk.Label(header, text="Выбери не более пяти каналов:").pack(side="left")
        self.refresh_button = ttk.Button(header, text="Обновить список", command=self.refresh_channels, state="disabled")
        self.refresh_button.pack(side="right")

        list_frame = ttk.Frame(channels_box)
        list_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)

        self.channel_list = tk.Listbox(
            list_frame,
            selectmode=tk.MULTIPLE,
            exportselection=False,
            height=12,
            bg="#2b2d31",
            fg="#f2f3f5",
            selectbackground="#4752c4",
            selectforeground="#ffffff",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#3f4147",
            font=("Segoe UI", 10),
        )
        self.channel_list.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.channel_list.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.channel_list.configure(yscrollcommand=scrollbar.set)

        message_box = ttk.LabelFrame(outer, text=" Сообщение ", padding=12)
        message_box.pack(fill="x", pady=(0, 12))
        self.message_text = tk.Text(
            message_box,
            height=5,
            wrap="word",
            bg="#2b2d31",
            fg="#f2f3f5",
            insertbackground="#f2f3f5",
            relief="flat",
            padx=9,
            pady=8,
            font=("Segoe UI", 10),
        )
        self.message_text.pack(fill="x")
        self.message_text.bind("<KeyRelease>", self._update_char_count)
        self.char_count = ttk.Label(message_box, text="0 / 2000", style="Muted.TLabel")
        self.char_count.pack(anchor="e", pady=(5, 0))

        controls = ttk.Frame(outer)
        controls.pack(fill="x")
        self.status_label = ttk.Label(controls, text="Не подключено", style="Muted.TLabel")
        self.status_label.pack(side="left", fill="x", expand=True)
        self.send_button = ttk.Button(controls, text="Отправить в выбранные каналы", command=self.send_message, state="disabled")
        self.send_button.pack(side="right")

        ttk.Label(
            outer,
            text=(
                "Защита от случайной рассылки: до 5 каналов за запуск, подтверждение перед отправкой, "
                "пауза между каналами и 60-секундный интервал между запусками. Упоминания отключены."
            ),
            style="Muted.TLabel",
            wraplength=710,
        ).pack(anchor="w", pady=(12, 0))

    def _safe_after(self, callback) -> None:
        if self.closing:
            return
        try:
            self.root.after(0, callback)
        except tk.TclError:
            pass

    def _set_status(self, text: str, error: bool = False) -> None:
        if self.closing:
            return
        self.status_label.configure(text=text, foreground="#ed4245" if error else "#b5bac1")

    def _update_char_count(self, _event=None) -> None:
        text = self.message_text.get("1.0", "end-1c")
        self.char_count.configure(text=f"{len(text)} / {MAX_MESSAGE_LENGTH}")

    def connect_bot(self) -> None:
        if discord is None:
            return
        token = self.token_var.get().strip()
        if not token:
            messagebox.showwarning("Нужен токен", "Вставь токен Discord Bot.")
            return
        if self.bot_thread and self.bot_thread.is_alive():
            messagebox.showinfo("Уже подключено", "Бот уже подключается или подключён.")
            return

        intents = discord.Intents.default()
        self.client = discord.Client(intents=intents)

        @self.client.event
        async def on_ready():
            self._safe_after(self._on_bot_ready)

        @self.client.event
        async def on_disconnect():
            self._safe_after(lambda: self._set_status("Соединение прервано; Discord пытается переподключиться…", error=True))

        self.connect_button.configure(state="disabled")
        self.disconnect_button.configure(state="normal")
        self.token_entry.configure(state="disabled")
        self._set_status("Подключение к Discord…")

        def runner() -> None:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            try:
                assert self.client is not None
                self.loop.run_until_complete(self.client.start(token))
            except discord.LoginFailure:
                self._safe_after(lambda: self._connection_failed("Неверный токен. Проверь Bot Token."))
            except Exception as exc:
                self._safe_after(lambda message=str(exc): self._connection_failed(f"Ошибка подключения: {message}"))
            finally:
                try:
                    pending = asyncio.all_tasks(self.loop)
                    for task in pending:
                        task.cancel()
                    if pending:
                        self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                    self.loop.close()
                except Exception:
                    pass
                self._safe_after(self._on_bot_stopped)

        self.bot_thread = threading.Thread(target=runner, name="DiscordBotThread", daemon=True)
        self.bot_thread.start()

    def _connection_failed(self, message: str) -> None:
        self._set_status(message, error=True)
        messagebox.showerror("Ошибка подключения", message)
        self.connect_button.configure(state="normal")
        self.disconnect_button.configure(state="disabled")
        self.token_entry.configure(state="normal")

    def _on_bot_ready(self) -> None:
        if not self.client or not self.client.user:
            return
        self._set_status(f"Подключено как {self.client.user}")
        self.refresh_button.configure(state="normal")
        self.send_button.configure(state="normal")
        self.connect_button.configure(state="disabled")
        self.disconnect_button.configure(state="normal")
        self.refresh_channels()

    def refresh_channels(self) -> None:
        if not self.client or not self.client.is_ready():
            return
        rows: list[discord.TextChannel] = []
        for guild in self.client.guilds:
            member = guild.me
            if member is None and self.client.user is not None:
                member = guild.get_member(self.client.user.id)
            if member is None:
                continue
            for channel in guild.text_channels:
                try:
                    permissions = channel.permissions_for(member)
                except Exception:
                    continue
                if permissions.view_channel and permissions.send_messages:
                    rows.append(channel)

        rows.sort(key=lambda c: (c.guild.name.casefold(), c.name.casefold()))
        self.channel_rows = rows
        self.channel_list.delete(0, tk.END)
        for channel in rows:
            self.channel_list.insert(tk.END, f"{channel.guild.name}  /  #{channel.name}")
        self._set_status(f"Подключено · доступно каналов: {len(rows)}")

    def send_message(self) -> None:
        if not self.client or not self.client.is_ready() or not self.loop:
            messagebox.showwarning("Нет подключения", "Сначала подключи Discord-бота.")
            return
        text = self.message_text.get("1.0", "end-1c").strip()
        if not text:
            messagebox.showwarning("Пустое сообщение", "Введи текст сообщения.")
            return
        if len(text) > MAX_MESSAGE_LENGTH:
            messagebox.showwarning("Слишком длинно", f"Discord ограничивает сообщение {MAX_MESSAGE_LENGTH} символами.")
            return

        selected_indices = list(self.channel_list.curselection())
        if not selected_indices:
            messagebox.showwarning("Не выбраны каналы", "Выбери хотя бы один канал.")
            return
        if len(selected_indices) > MAX_CHANNELS_PER_SEND:
            messagebox.showwarning("Слишком много каналов", f"За один запуск можно выбрать не более {MAX_CHANNELS_PER_SEND} каналов.")
            return

        now = time.monotonic()
        remaining = SEND_COOLDOWN_SECONDS - (now - self.last_send_at)
        if remaining > 0:
            messagebox.showinfo("Пауза", f"Перед следующим запуском подожди ещё {int(remaining) + 1} сек.")
            return

        selected = [self.channel_rows[i] for i in selected_indices]
        preview = "\n".join(f"• {channel.guild.name} / #{channel.name}" for channel in selected)
        approved = messagebox.askyesno(
            "Подтверждение отправки",
            f"Отправить это сообщение в {len(selected)} канал(ов)?\n\n{preview}\n\n"
            f"Текст:\n{text[:500]}{'…' if len(text) > 500 else ''}",
        )
        if not approved:
            return

        self.sending = True
        self.send_button.configure(state="disabled")
        self.last_send_at = time.monotonic()
        self._set_status("Отправка…")
        future = asyncio.run_coroutine_threadsafe(self._send_to_channels(text, selected), self.loop)

        def done_callback(fut) -> None:
            try:
                successes, errors = fut.result()
                summary = f"Готово: успешно отправлено в {successes} канал(ов)."
                if errors:
                    summary += "\n\nНе удалось отправить:\n" + "\n".join(errors[:8])
                self._safe_after(lambda: messagebox.showinfo("Результат", summary))
                self._safe_after(lambda: self._set_status(f"Завершено · успешно: {successes}, ошибок: {len(errors)}"))
            except Exception as exc:
                message = str(exc)
                self._safe_after(lambda: messagebox.showerror("Ошибка отправки", message))
                self._safe_after(lambda: self._set_status("Ошибка отправки", error=True))
            finally:
                self.sending = False
                self._safe_after(lambda: self.send_button.configure(state="normal" if self.client and self.client.is_ready() else "disabled"))

        future.add_done_callback(done_callback)

    async def _send_to_channels(self, text: str, channels: list[discord.TextChannel]) -> tuple[int, list[str]]:
        successes = 0
        errors: list[str] = []
        for index, channel in enumerate(channels):
            try:
                await channel.send(text, allowed_mentions=discord.AllowedMentions.none())
                successes += 1
            except discord.Forbidden:
                errors.append(f"{channel.guild.name} / #{channel.name}: нет разрешения на отправку")
            except discord.HTTPException as exc:
                errors.append(f"{channel.guild.name} / #{channel.name}: ошибка Discord ({exc.status})")
            except Exception as exc:
                errors.append(f"{channel.guild.name} / #{channel.name}: {exc}")

            if index < len(channels) - 1:
                await asyncio.sleep(CHANNEL_DELAY_SECONDS)
        return successes, errors

    def disconnect_bot(self) -> None:
        if self.client and self.loop and self.loop.is_running():
            self._set_status("Отключение…")
            try:
                asyncio.run_coroutine_threadsafe(self.client.close(), self.loop)
            except RuntimeError:
                self._on_bot_stopped()
        else:
            self._on_bot_stopped()

    def _on_bot_stopped(self) -> None:
        if self.closing:
            return
        self.channel_rows = []
        try:
            self.channel_list.delete(0, tk.END)
            self.refresh_button.configure(state="disabled")
            self.send_button.configure(state="disabled")
            self.connect_button.configure(state="normal")
            self.disconnect_button.configure(state="disabled")
            self.token_entry.configure(state="normal")
            self._set_status("Не подключено")
        except tk.TclError:
            pass

    def _on_close(self) -> None:
        self.closing = True
        if self.client and self.loop and self.loop.is_running():
            try:
                asyncio.run_coroutine_threadsafe(self.client.close(), self.loop)
            except RuntimeError:
                pass
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    DiscordMessageManager(root)
    root.mainloop()


if __name__ == "__main__":
    main()
