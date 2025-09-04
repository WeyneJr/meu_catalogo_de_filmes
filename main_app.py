# meu_catalogo_de_filmes/main_app.py

import customtkinter as ctk
from PIL import Image
import os
import io
import threading
import unicodedata
import shutil
import webbrowser
from tkinter import filedialog, messagebox as tk_messagebox
import csv
import requests
import tkinter as tk

from src.database import Database
from src.importer import import_from_csv
from src.config import save_config, get_tmdb_api_key, create_config

class MovieCatalogApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Meu Catálogo de Filmes")
        self.geometry("1200x700")

        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        create_config()
        
        self.db = Database()
        self.conn = self.db.connect()
        if self.conn:
            self.db.create_table(self.conn)
        else:
            self.after(200, self.destroy)
            return

        self.grid_columnconfigure(0, weight=1, minsize=250)
        self.grid_columnconfigure(1, weight=3, minsize=400)
        self.grid_rowconfigure(0, weight=1)
        
        self.catalog_frame = ctk.CTkFrame(self, corner_radius=10)
        self.catalog_frame.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        
        self.search_bar_frame = ctk.CTkFrame(self.catalog_frame, fg_color="transparent")
        self.search_bar_frame.pack(fill="x", padx=10, pady=10)
        
        self.search_entry = ctk.CTkEntry(self.search_bar_frame, placeholder_text="Filtrar catálogo...")
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_entry.bind("<KeyRelease>", self.search_local_catalog)
        
        self.tmdb_search_button = ctk.CTkButton(self.search_bar_frame, text="Buscar no TMDB", command=self.open_tmdb_search_window)
        self.tmdb_search_button.pack(side="right", padx=(10, 0))

        self.catalog_list_frame = ctk.CTkScrollableFrame(self.catalog_frame, fg_color="#2B2B2B")
        self.catalog_list_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        self.details_frame = ctk.CTkFrame(self, corner_radius=10)
        self.details_frame.grid(row=0, column=1, padx=10, pady=10, sticky="nsew")
        self.details_label = ctk.CTkLabel(self.details_frame, text="Selecione um filme para ver os detalhes", font=ctk.CTkFont(size=20))
        self.details_label.pack(pady=20)
        
        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.grid(row=1, column=0, columnspan=2, pady=10)
        button_frame.grid_columnconfigure(0, weight=1)
        button_frame.grid_columnconfigure(1, weight=1)
        button_frame.grid_columnconfigure(2, weight=1)
        button_frame.grid_columnconfigure(3, weight=1)
        button_frame.grid_columnconfigure(4, weight=1)
        
        self.import_button = ctk.CTkButton(button_frame, text="Importar CSV", command=self.import_catalog_threaded)
        self.import_button.grid(row=0, column=0, padx=5)
        
        self.add_manual_button = ctk.CTkButton(button_frame, text="Adicionar Manualmente", command=self.open_add_manual_window)
        self.add_manual_button.grid(row=0, column=1, padx=5)
        
        self.export_button = ctk.CTkButton(button_frame, text="Exportar Backup", command=self.export_database_backup)
        self.export_button.grid(row=0, column=2, padx=5)

        self.import_db_button = ctk.CTkButton(button_frame, text="Importar Backup", command=self.import_database_backup)
        self.import_db_button.grid(row=0, column=3, padx=5)

        self.options_button = ctk.CTkButton(button_frame, text="Opções", command=self.open_options_window)
        self.options_button.grid(row=0, column=4, padx=5)
        
        self.movie_widgets = {}
        self.all_movies_data = [] 
        self.current_selected_movie_id = None
        
        self.load_catalog()

        self.create_context_menu()
    
    def create_context_menu(self):
        self.context_menu = tk.Menu(self, tearoff=0)
        self.context_menu.add_command(label="Atualizar pelo TMDB", command=self.update_selected_movie)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="Editar Filme", command=self.edit_selected_movie)
        self.context_menu.add_command(label="Excluir Filme", command=self.delete_selected_movie)

    def on_right_click(self, event, movie_id):
        self.selected_movie_id = movie_id
        try:
            self.context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.context_menu.grab_release()

    def update_selected_movie(self):
        if self.selected_movie_id:
            self.update_from_tmdb(self.selected_movie_id)
            self.selected_movie_id = None

    def edit_selected_movie(self):
        if self.selected_movie_id:
            self.edit_movie(self.selected_movie_id)
            self.selected_movie_id = None

    def delete_selected_movie(self):
        if self.selected_movie_id:
            self.delete_movie(self.selected_movie_id)
            self.selected_movie_id = None

    def search_local_catalog(self, event=None):
        query = self.search_entry.get().strip().lower()

        filtered_movies = [
            movie for movie in self.all_movies_data
            if query in movie.get('titulo_traduzido', '').lower() or
                query in movie.get('titulo_original', '').lower()
        ]

        self.create_movie_widgets(filtered_movies)

    def open_add_manual_window(self):
        manual_window = ctk.CTkToplevel(self)
        manual_window.title("Adicionar Filme Manualmente")
        manual_window.geometry("500x600")
        manual_window.grab_set()

        fields_frame = ctk.CTkScrollableFrame(manual_window)
        fields_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        fields = {
            "Título Traduzido": ctk.CTkEntry(fields_frame),
            "Título Original": ctk.CTkEntry(fields_frame),
            "Ano": ctk.CTkEntry(fields_frame),
            "Direção": ctk.CTkEntry(fields_frame),
            "Elenco": ctk.CTkEntry(fields_frame),
            "Duração (min)": ctk.CTkEntry(fields_frame),
            "País de Produção": ctk.CTkEntry(fields_frame),
            "Gêneros": ctk.CTkEntry(fields_frame),
        }

        for label, widget in fields.items():
            ctk.CTkLabel(fields_frame, text=label, anchor="w").pack(pady=(10, 0), anchor="w")
            widget.pack(fill="x", pady=(0, 10))

        sinopse_label = ctk.CTkLabel(fields_frame, text="Sinopse", anchor="w")
        sinopse_label.pack(pady=(10, 0), anchor="w")
        sinopse_textbox = ctk.CTkTextbox(fields_frame, height=150)
        sinopse_textbox.pack(fill="x", pady=(0, 10))

        poster_data = None
        def load_poster():
            nonlocal poster_data
            file_path = filedialog.askopenfilename(filetypes=[("Image files", "*.png;*.jpg;*.jpeg")])
            if file_path:
                try:
                    with open(file_path, "rb") as f:
                        poster_data = f.read()
                    tk_messagebox.showinfo("Sucesso", "Capa carregada com sucesso!")
                except Exception as e:
                    tk_messagebox.showerror("Erro", f"Não foi possível carregar a imagem: {e}")

        def save_manual_movie():
            nonlocal poster_data
            if poster_data:
                try:
                    img = Image.open(io.BytesIO(poster_data))
                    img.thumbnail((500, 750), Image.Resampling.LANCZOS)

                    byte_io = io.BytesIO()
                    img.save(byte_io, format='JPEG')
                    poster_data = byte_io.getvalue()

                except Exception as e:
                    tk_messagebox.showwarning("Aviso", f"Não foi possível redimensionar a imagem. Será salva no tamanho original: {e}")

            movie_data = {
                "titulo_traduzido": fields["Título Traduzido"].get(),
                "titulo_original": fields["Título Original"].get(),
                "ano": int(fields["Ano"].get()) if fields["Ano"].get().isdigit() else None,
                "direcao": fields["Direção"].get(),
                "elenco": fields["Elenco"].get(),
                "duracao": int(fields["Duração (min)"].get()) if fields["Duração (min)"].get().isdigit() else None,
                "pais_producao": fields["País de Produção"].get(),
                "generos": fields["Gêneros"].get(),
                "sinopse": sinopse_textbox.get("1.0", ctk.END).strip(),
                "poster_data": poster_data,
                "is_manual": 1,
                "is_new": 1
            }
            if self.db.add_manual_movie(self.conn, movie_data):
                tk_messagebox.showinfo("Sucesso", "Filme adicionado manualmente!")
                manual_window.destroy()
                self.load_catalog()
            else:
                tk_messagebox.showerror("Erro", "Falha ao adicionar o filme. Verifique os dados.")

        load_poster_button = ctk.CTkButton(fields_frame, text="Carregar Capa do PC", command=load_poster)
        load_poster_button.pack(pady=10)

        save_button = ctk.CTkButton(manual_window, text="Salvar Filme", command=save_manual_movie)
        save_button.pack(pady=10)


    def open_tmdb_search_window(self):
        query = self.search_entry.get().strip()
        search_window = TmdbSearchWindow(self, query)
        search_window.wait_window()
        self.load_catalog()

    def export_database_backup(self):
        file_path = filedialog.asksaveasfilename(
            defaultextension=".db",
            filetypes=[("Database files", "*.db"), ("All files", "*.*")],
            initialfile="catalog_backup.db"
        )
        if file_path:
            try:
                shutil.copy(self.db.db_name, file_path)
                tk_messagebox.showinfo("Sucesso", f"Backup exportado para:\n{file_path}")
            except Exception as e:
                tk_messagebox.showerror("Erro", f"Falha ao exportar o backup: {e}")

    def import_database_backup(self):
        file_path = filedialog.askopenfilename(
            defaultextension=".db",
            filetypes=[("Database files", "*.db"), ("All files", "*.*")]
        )
        if file_path:
            confirm = tk_messagebox.askyesno(
                "Confirmar Importação",
                "Esta ação irá substituir o seu catálogo atual. Deseja continuar?\n\nO programa será fechado após a importação para que as mudanças tenham efeito."
            )
            if confirm:
                try:
                    self.conn.close()
                    shutil.copy(file_path, self.db.db_name)
                    tk_messagebox.showinfo("Sucesso", "Backup importado com sucesso.\nO programa será fechado. Por favor, reinicie para ver as mudanças.")
                    self.destroy()
                except Exception as e:
                    tk_messagebox.showerror("Erro", f"Falha ao importar o backup: {e}")
                    self.conn = self.db.connect()

    def open_options_window(self):
        options_window = ctk.CTkToplevel(self)
        options_window.title("Opções")
        options_window.geometry("350x150")
        options_window.attributes("-topmost", True)
        
        label = ctk.CTkLabel(options_window, text="Chave da API do TMDB:")
        label.pack(pady=10)
        
        api_key_entry = ctk.CTkEntry(options_window, width=300)
        api_key_entry.insert(0, get_tmdb_api_key())
        api_key_entry.pack(pady=5)
        
        def save_and_close():
            new_key = api_key_entry.get()
            save_config({'tmdb_api_key': new_key})
            options_window.destroy()
            tk_messagebox.showinfo("Sucesso", "Chave da API salva com sucesso!")

        save_button = ctk.CTkButton(options_window, text="Salvar", command=save_and_close)
        save_button.pack(pady=10)

    def import_catalog_threaded(self):
        file_path = filedialog.askopenfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if not file_path:
            return
            
        self.progress_window = ctk.CTkToplevel(self)
        self.progress_window.title("Importando...")
        self.progress_window.geometry("300x100")
        self.progress_window.attributes("-topmost", True)
        self.progress_window.grab_set()

        self.progress_label = ctk.CTkLabel(self.progress_window, text="Iniciando importação...")
        self.progress_label.pack(padx=20, pady=10)
        
        self.progress_bar = ctk.CTkProgressBar(self.progress_window, width=250)
        self.progress_bar.pack(padx=20, pady=(0, 10))
        self.progress_bar.set(0)
        
        import_thread = threading.Thread(target=self._run_import_in_thread, args=(file_path,))
        import_thread.start()

    def _update_progress_ui(self, current, total):
        progress_text = f"Importando {current} de {total} filmes..."
        self.progress_label.configure(text=progress_text)
        if total > 0:
            self.progress_bar.set(current / total)

    def _run_import_in_thread(self, file_path):
        try:
            not_found = import_from_csv(self.db, self.conn, file_path, self._update_progress_ui)
            self.after(0, lambda: self._on_import_complete(not_found))
        except Exception as e:
            self.after(0, lambda msg=str(e): self._on_import_error(msg))

    def _on_import_complete(self, not_found):
        self.progress_window.destroy()
        self.load_catalog()
        if not_found:
            self.create_and_open_log(not_found)
            tk_messagebox.showwarning("Aviso", f"Importação concluída, mas com erros. {len(not_found)} filmes não puderam ser importados. O log foi gerado.")
        else:
            tk_messagebox.showinfo("Sucesso", "Todos os filmes foram importados com sucesso!")

    def _on_import_error(self, error_message):
        self.progress_window.destroy()
        tk_messagebox.showerror("Erro de Importação", f"Ocorreu um erro ao importar o arquivo: {error_message}")

    def create_and_open_log(self, not_found_list):
        log_path = "import_log.txt"
        with open(log_path, "w", encoding="utf-8") as f:
            f.write("Filmes não encontrados e não importados:\n\n")
            for title in not_found_list:
                f.write(f"- {title}\n")
        
        if os.name == 'nt':
            os.startfile(log_path)
        elif os.name == 'posix':
            webbrowser.open_new_tab(log_path)

    def load_catalog(self):
        self.search_entry.delete(0, ctk.END)
        for widget in self.catalog_list_frame.winfo_children():
            widget.destroy()

        self.all_movies_data = self.db.get_all_movies(self.conn)
        
        def sort_key_func(movie):
            title = movie.get('titulo_traduzido') if movie.get('titulo_traduzido') else ""
            return unicodedata.normalize('NFKD', title).encode('ascii', 'ignore').decode('utf-8').lower()
        
        movies_sorted = sorted(self.all_movies_data, key=sort_key_func)
        self.all_movies_data = movies_sorted
        
        self.movie_widgets = {}
        self.create_movie_widgets(self.all_movies_data)

    def create_movie_widgets(self, movies):
        for widget in self.catalog_list_frame.winfo_children():
            widget.destroy()

        if not movies:
            no_results_label = ctk.CTkLabel(self.catalog_list_frame, text="Nenhum filme encontrado.", anchor="center")
            no_results_label.pack(pady=20)
            return

        for i, movie in enumerate(movies):
            movie_id = movie.get('id')
            movie_title_pt = movie.get('titulo_traduzido')
            movie_title_original = movie.get('titulo_original')

            display_text = f"{i+1}. {movie_title_pt}"
            if movie_title_original and movie_title_original != movie_title_pt:
                display_text += f" ({movie_title_original})"

            if movie.get('is_new', 0) == 1:
                display_text += " (Novo)"

            fg_color = "#2B2B2B"
            text_color = "white"

            if movie.get('is_manual', 0) == 1:
                fg_color = "#4D4D4D"
            elif movie.get('is_new', 0) == 1:
                fg_color = "darkorange"

            movie_label = ctk.CTkLabel(self.catalog_list_frame,
                                       text=display_text,
                                       fg_color=fg_color,
                                       text_color=text_color,
                                       corner_radius=6,
                                       justify="left",
                                       anchor="w",
                                       height=28)
            
            movie_label.pack(fill="x", pady=1)
            movie_label.bind("<Button-1>", lambda event, movie_id=movie_id: self.show_movie_details(movie_id))
            movie_label.bind("<Button-3>", lambda event, movie_id=movie_id: self.on_right_click(event, movie_id))
            self.movie_widgets[movie_id] = movie_label
            
          
    def show_movie_details(self, movie_id):
        self.db.mark_as_viewed(self.conn, movie_id)
        
        self.load_catalog()
        
        movie_data = self.db.get_movie_by_id(self.conn, movie_id)
        if not movie_data:
            return

        for widget in self.details_frame.winfo_children():
            widget.destroy()

        for widget_id, widget_instance in self.movie_widgets.items():
            if widget_id == movie_id:
                widget_instance.configure(fg_color="#3B8ED0", text_color="white")
            else:
                movie_data_for_widget = self.db.get_movie_by_id(self.conn, widget_id)
                if movie_data_for_widget.get('is_manual', 0) == 1:
                    widget_instance.configure(fg_color="#4D4D4D", text_color="white")
                elif movie_data_for_widget.get('is_new', 0) == 1:
                    widget_instance.configure(fg_color="darkorange", text_color="white")
                else:
                    widget_instance.configure(fg_color="#2B2B2B", text_color="white")
        
        details_main_frame = ctk.CTkFrame(self.details_frame, fg_color="transparent")
        details_main_frame.pack(fill="both", expand=True)
        
        poster_and_text_frame = ctk.CTkFrame(details_main_frame, fg_color="transparent")
        poster_and_text_frame.pack(pady=10)

        if movie_data.get('poster_data'):
            try:
                original_image = Image.open(io.BytesIO(movie_data.get('poster_data')))
                ctk_image = ctk.CTkImage(light_image=original_image, dark_image=original_image, size=(original_image.width, original_image.height))
                
                poster_label = ctk.CTkLabel(poster_and_text_frame, image=ctk_image, text="")
                poster_label.pack(side="left", padx=10)

                # Novo código: Exibe o tamanho da imagem em KB
                image_size_kb = len(movie_data.get('poster_data')) / 1024
                size_label = ctk.CTkLabel(poster_and_text_frame, text=f"{image_size_kb:.2f} KB")
                size_label.pack(side="left", anchor="s")

            except Exception as e:
                print(f"Erro ao carregar imagem: {e}")
        
        details_text_frame = ctk.CTkFrame(poster_and_text_frame, fg_color="transparent")
        details_text_frame.pack(side="right", padx=10, fill="both", expand=True)

        title_label = ctk.CTkLabel(details_text_frame, text=f"{movie_data.get('titulo_traduzido')} ({movie_data.get('ano')})", font=ctk.CTkFont(size=20, weight="bold"), wraplength=400, justify="left")
        title_label.pack(pady=5, padx=0, anchor="w")

        original_title_label = ctk.CTkLabel(details_text_frame, text=f"Título Original: {movie_data.get('titulo_original')}", wraplength=400, justify="left")
        original_title_label.pack(pady=2, padx=0, anchor="w")

        direcao_label = ctk.CTkLabel(details_text_frame, text=f"Direção: {movie_data.get('direcao')}", wraplength=400, justify="left")
        direcao_label.pack(pady=2, padx=0, anchor="w")

        elenco_label = ctk.CTkLabel(details_text_frame, text=f"Elenco: {movie_data.get('elenco')}", wraplength=400, justify="left")
        elenco_label.pack(pady=2, padx=0, anchor="w")

        duracao_label = ctk.CTkLabel(details_text_frame, text=f"Duração: {movie_data.get('duracao')} min", wraplength=400, justify="left")
        duracao_label.pack(pady=2, padx=0, anchor="w")

        generos_label = ctk.CTkLabel(details_text_frame, text=f"Gêneros: {movie_data.get('generos')}", wraplength=400, justify="left")
        generos_label.pack(pady=2, padx=0, anchor="w")
        
        pais_producao_label = ctk.CTkLabel(details_text_frame, text=f"País de Produção: {movie_data.get('pais_producao')}", wraplength=400, justify="left")
        pais_producao_label.pack(pady=2, padx=0, anchor="w")

        sinopse_label = ctk.CTkLabel(details_main_frame, text=f"Sinopse: {movie_data.get('sinopse')}", wraplength=600, justify="left")
        sinopse_label.pack(pady=10, padx=20, anchor="w")

        action_button_frame = ctk.CTkFrame(self.details_frame, fg_color="transparent")
        action_button_frame.pack(pady=10)
        
        update_tmdb_button = ctk.CTkButton(action_button_frame, text="Atualizar pelo TMDB", command=lambda: self.update_from_tmdb(movie_id))
        update_tmdb_button.pack(side="left", padx=10)
        
        edit_button = ctk.CTkButton(action_button_frame, text="Editar", command=lambda: self.edit_movie(movie_id))
        edit_button.pack(side="left", padx=10)
        
        delete_button = ctk.CTkButton(action_button_frame, text="Excluir", fg_color="red", hover_color="#990000", command=lambda: self.delete_movie(movie_id))
        delete_button.pack(side="left", padx=10)
        
    def update_from_tmdb(self, movie_id):
        from src.importer import search_tmdb_for_movie

        movie_data = self.db.get_movie_by_id(self.conn, movie_id)
        if not movie_data:
            tk_messagebox.showerror("Erro", "Filme não encontrado no banco de dados.")
            return

        title_to_search = movie_data.get('titulo_traduzido')
        if not title_to_search:
            title_to_search = movie_data.get('titulo_original')
        
        year_to_search = movie_data.get('ano')

        if not title_to_search or not year_to_search:
            tk_messagebox.showerror("Erro", "Título e ano são necessários para buscar no TMDB.")
            return

        def run_update():
            try:
                tmdb_data = search_tmdb_for_movie(title_to_search, year_to_search)
                if tmdb_data:
                    if self.db.update_movie(self.conn, movie_id, tmdb_data):
                        self.after(0, lambda: tk_messagebox.showinfo("Sucesso", "Dados do filme atualizados pelo TMDB!"))
                        self.after(0, self.load_catalog)
                        self.after(0, lambda: self.show_movie_details(movie_id))
                    else:
                        self.after(0, lambda: tk_messagebox.showerror("Erro", "Falha ao salvar os dados atualizados."))
                else:
                    self.after(0, lambda: tk_messagebox.showwarning("Aviso", "Não foi possível encontrar dados no TMDB para este filme."))
            except Exception as e:
                self.after(0, lambda: tk_messagebox.showerror("Erro", f"Ocorreu um erro durante a atualização: {e}"))

        update_thread = threading.Thread(target=run_update)
        update_thread.start()

    def edit_movie(self, movie_id):
        movie_data = self.db.get_movie_by_id(self.conn, movie_id)
        if not movie_data:
            return

        edit_window = ctk.CTkToplevel(self)
        edit_window.title(f"Editar: {movie_data.get('titulo_traduzido')}")
        edit_window.geometry("500x750")
        edit_window.grab_set()

        fields_frame = ctk.CTkScrollableFrame(edit_window)
        fields_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        fields = {
            "Título Traduzido": ctk.CTkEntry(fields_frame),
            "Título Original": ctk.CTkEntry(fields_frame),
            "Ano": ctk.CTkEntry(fields_frame),
            "Direção": ctk.CTkEntry(fields_frame),
            "Elenco": ctk.CTkEntry(fields_frame),
            "Duração (min)": ctk.CTkEntry(fields_frame),
            "País de Produção": ctk.CTkEntry(fields_frame),
            "Gêneros": ctk.CTkEntry(fields_frame),
        }

        for label, widget in fields.items():
            ctk.CTkLabel(fields_frame, text=label, anchor="w").pack(pady=(10, 0), anchor="w")
            widget.pack(fill="x", pady=(0, 10))

        sinopse_label = ctk.CTkLabel(fields_frame, text="Sinopse", anchor="w")
        sinopse_label.pack(pady=(10, 0), anchor="w")
        sinopse_textbox = ctk.CTkTextbox(fields_frame, height=150)
        sinopse_textbox.pack(fill="x", pady=(0, 10))

        is_manual_var = ctk.StringVar(value="on" if movie_data.get('is_manual') else "off")
        is_manual_checkbox = ctk.CTkCheckBox(fields_frame, text="Filme Editado Manualmente", variable=is_manual_var, onvalue="on", offvalue="off")
        is_manual_checkbox.pack(pady=10, anchor="w")

        fields["Título Traduzido"].insert(0, movie_data.get('titulo_traduzido', ''))
        fields["Título Original"].insert(0, movie_data.get('titulo_original', ''))
        fields["Ano"].insert(0, str(movie_data.get('ano', '')))
        fields["Direção"].insert(0, movie_data.get('direcao', ''))
        fields["Elenco"].insert(0, movie_data.get('elenco', ''))
        fields["Duração (min)"].insert(0, str(movie_data.get('duracao', '')))
        fields["País de Produção"].insert(0, movie_data.get('pais_producao', ''))
        fields["Gêneros"].insert(0, movie_data.get('generos', ''))
        sinopse_textbox.insert("end", movie_data.get('sinopse', ''))

        def load_poster():
            file_path = filedialog.askopenfilename(filetypes=[("Image files", "*.png;*.jpg;*.jpeg")])
            if file_path:
                try:
                    with open(file_path, "rb") as f:
                        poster_data = f.read()
                        
                    updated_data = {"poster_data": poster_data}
                    if self.db.update_movie(self.conn, movie_id, updated_data):
                        tk_messagebox.showinfo("Sucesso", "Capa do filme atualizada!")
                        self.show_movie_details(movie_id)
                    else:
                        tk_messagebox.showerror("Erro", "Falha ao atualizar a capa.")
                except Exception as e:
                    tk_messagebox.showerror("Erro", f"Não foi possível carregar a imagem: {e}")

        def save_changes():
            updated_data = {
                "titulo_traduzido": fields["Título Traduzido"].get(),
                "titulo_original": fields["Título Original"].get(),
                "ano": int(fields["Ano"].get()) if fields["Ano"].get().isdigit() else None,
                "direcao": fields["Direção"].get(),
                "elenco": fields["Elenco"].get(),
                "duracao": int(fields["Duração (min)"].get()) if fields["Duração (min)"].get().isdigit() else None,
                "pais_producao": fields["País de Produção"].get(),
                "generos": fields["Gêneros"].get(),
                "sinopse": sinopse_textbox.get("1.0", ctk.END).strip(),
                "is_manual": 1 if is_manual_var.get() == "on" else 0
            }
            if self.db.update_movie(self.conn, movie_id, updated_data):
                tk_messagebox.showinfo("Sucesso", "Filme atualizado com sucesso!")
                self.load_catalog()
                self.show_movie_details(movie_id)
                edit_window.destroy()
            else:
                tk_messagebox.showerror("Erro", "Falha ao atualizar o filme.")

        load_poster_button = ctk.CTkButton(fields_frame, text="Carregar Capa do PC", command=load_poster)
        load_poster_button.pack(pady=10)

        save_button = ctk.CTkButton(edit_window, text="Salvar Alterações", command=save_changes)
        save_button.pack(pady=10)

    def delete_movie(self, movie_id):
        confirm = tk_messagebox.askyesno("Confirmar Exclusão", "Tem certeza que deseja excluir este filme?")
        if confirm:
            if self.db.delete_movie(self.conn, movie_id):
                tk_messagebox.showinfo("Sucesso", "Filme excluído com sucesso!")
                self.load_catalog()
                for widget in self.details_frame.winfo_children():
                    widget.destroy()
                self.details_label = ctk.CTkLabel(self.details_frame, text="Selecione um filme para ver os detalhes", font=ctk.CTkFont(size=20))
                self.details_label.pack(pady=20)
            else:
                tk_messagebox.showerror("Erro", "Falha ao excluir o filme.")

    def on_closing(self):
        if self.conn:
            self.conn.close()
        self.destroy()

class TmdbSearchWindow(ctk.CTkToplevel):
    def __init__(self, master, initial_query=""):
        super().__init__(master)
        self.master = master
        self.title("Buscar Filmes no TMDB")
        self.geometry("800x600")
        self.attributes("-topmost", True)
        self.grab_set()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        
        search_frame = ctk.CTkFrame(self, fg_color="transparent")
        search_frame.grid(row=0, column=0, padx=10, pady=(10, 0), sticky="ew")
        self.search_entry = ctk.CTkEntry(search_frame, placeholder_text="Título do Filme...", width=400)
        self.search_entry.pack(side="left", padx=(0, 10))
        self.search_entry.insert(0, initial_query)
        self.search_entry.bind("<Return>", lambda event: self.perform_search())
        search_button = ctk.CTkButton(search_frame, text="Buscar", command=self.perform_search)
        search_button.pack(side="left")

        self.results_frame = ctk.CTkScrollableFrame(self)
        self.results_frame.grid(row=1, column=0, padx=10, pady=(10, 20), sticky="nsew")
        
        if initial_query:
            self.perform_search()

    def perform_search(self):
        query = self.search_entry.get().strip()
        if not query:
            return

        for widget in self.results_frame.winfo_children():
            widget.destroy()
            
        loading_label = ctk.CTkLabel(self.results_frame, text="Buscando no TMDB...")
        loading_label.pack(pady=20)
        self.update()

        def run_search_in_thread():
            try:
                tmdb_api_key = get_tmdb_api_key()
                if not tmdb_api_key:
                    self.after(0, lambda: self.display_results(None, "Chave da API do TMDB não configurada. Por favor, adicione-a nas opções."))
                    return
                
                url = f"https://api.themoviedb.org/3/search/movie?query={query}&api_key={tmdb_api_key}&language=pt-BR"
                response = requests.get(url)
                response.raise_for_status()
                data = response.json()
                results = []
                for movie_result in data.get('results', []):
                    movie = {
                        "tmdb_id": movie_result.get('id'),
                        "titulo": movie_result.get('title'),
                        "titulo_traduzido": movie_result.get('title'),
                        "ano": movie_result.get('release_date', '')[:4] if movie_result.get('release_date') else None,
                        "sinopse": movie_result.get('overview', 'N/A'),
                        "poster_url": f"https://image.tmdb.org/t/p/w500{movie_result.get('poster_path')}" if movie_result.get('poster_path') else None
                    }
                    results.append(movie)

                self.after(0, lambda: self.display_results(results))
            except requests.exceptions.HTTPError as errh:
                self.after(0, lambda: self.display_results(None, f"Erro HTTP: {errh}"))
            except requests.exceptions.ConnectionError as errc:
                self.after(0, lambda: self.display_results(None, f"Erro de Conexão: {errc}"))
            except requests.exceptions.Timeout as errt:
                self.after(0, lambda: self.display_results(None, f"Timeout de Requisição: {errt}"))
            except requests.exceptions.RequestException as err:
                self.after(0, lambda: self.display_results(None, f"Erro na requisição: {err}"))
            except Exception as e:
                self.after(0, lambda: self.display_results(None, f"Ocorreu um erro: {e}"))
                
        search_thread = threading.Thread(target=run_search_in_thread)
        search_thread.start()
        
    def display_results(self, results, error=None):
        for widget in self.results_frame.winfo_children():
            widget.destroy()
        
        if error:
            error_label = ctk.CTkLabel(self.results_frame, text=f"Erro na busca: {error}", text_color="red")
            error_label.pack(pady=20)
            return
            
        if not results:
            no_results_label = ctk.CTkLabel(self.results_frame, text="Nenhum resultado encontrado no TMDB.", anchor="center")
            no_results_label.pack(pady=20)
            return

        for movie in results:
            movie_frame = ctk.CTkFrame(self.results_frame, corner_radius=10)
            movie_frame.pack(fill="x", padx=10, pady=5)
            
            poster_frame = ctk.CTkFrame(movie_frame, fg_color="transparent", width=70)
            poster_frame.pack(side="left", padx=(5, 0))

            try:
                if movie.get('poster_url'):
                    poster_response = requests.get(movie['poster_url'])
                    if poster_response.status_code == 200:
                        original_image = Image.open(io.BytesIO(poster_response.content))
                        original_image.thumbnail((70, 105), Image.Resampling.LANCZOS)
                        ctk_image = ctk.CTkImage(light_image=original_image, dark_image=original_image, size=(original_image.width, original_image.height))
                        poster_label = ctk.CTkLabel(poster_frame, image=ctk_image, text="")
                        poster_label.pack()
            except Exception as e:
                pass
            
            info_frame = ctk.CTkFrame(movie_frame, fg_color="transparent")
            info_frame.pack(side="left", padx=10, fill="x", expand=True)
            
            title_label = ctk.CTkLabel(info_frame, text=f"{movie.get('titulo')} ({movie.get('ano')})", font=ctk.CTkFont(weight="bold"), wraplength=450, justify="left")
            title_label.pack(pady=(5, 0), anchor="w")
            
            sinopse_label = ctk.CTkLabel(info_frame, text=movie.get('sinopse'), wraplength=450, justify="left")
            sinopse_label.pack(pady=(0, 5), anchor="w")

            add_button = ctk.CTkButton(movie_frame, text="Adicionar", width=100, command=lambda m=movie: self.add_movie_to_catalog(m))
            add_button.pack(side="right", padx=10, pady=10)
            
    def add_movie_to_catalog(self, movie_data):
        from src.importer import search_tmdb_for_movie
        
        movie_details = search_tmdb_for_movie(movie_data['titulo'], movie_data['ano'])
        
        if movie_details:
            if self.master.db.add_movie_from_tmdb(self.master.conn, movie_details):
                self.master.load_catalog()
                self.destroy()
                self.master.after(100, lambda: self._show_success_message(movie_details))


            else:
                tk_messagebox.showerror("Erro", "Falha ao adicionar o filme. Ele pode já existir.")
        else:
            tk_messagebox.showwarning("Aviso", "Não foi possível obter os detalhes completos do filme. Tente novamente.")

    def _show_success_message(self, movie_details):
        tk_messagebox.showinfo("Sucesso", f"Filme '{movie_details['titulo_traduzido']}' adicionado com sucesso!")

if __name__ == "__main__":
    app = MovieCatalogApp()
    app.mainloop()