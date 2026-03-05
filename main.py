import sys
import os
import shutil
import gc
from pathlib import Path
from PyQt6.QtWidgets import QWidget, QApplication, QFrame, QMessageBox, QProgressBar
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from ui.interface.atuaexe import Ui_AtuaExe
import hashlib
from datetime import datetime
import subprocess
import psutil
import time

class UpdateWorker(QThread):
    log_signal = pyqtSignal(str)
    progress_signal = pyqtSignal(int)
    status_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool) # Recebe True se o exe principal foi atualizado

    def __init__(self, config_file, main_exe_name):
        super().__init__()
        self.config_file = config_file
        self.main_exe_name = main_exe_name.lower() # Converter para minúsculo para comparação

    def calculate_file_hash(self, filepath):
        """Calcula hash MD5 do arquivo para comparação"""
        hash_md5 = hashlib.md5()
        try:
            with open(filepath, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    hash_md5.update(chunk)
            return hash_md5.hexdigest()
        except:
            return None

    def get_file_info(self, filepath):
        """Obtém informações do arquivo: tamanho, modificação, hash"""
        try:
            stat = os.stat(filepath)
            # file_hash = self.calculate_file_hash(filepath)
            return {
                'size': stat.st_size,
                'mtime': stat.st_mtime,
                # 'hash': file_hash
            }
        except:
            return None

    def should_update_file(self, source_file, dest_file):
        """Verifica se o arquivo deve ser atualizado comparando informações"""
        source_info = self.get_file_info(source_file)
        dest_info = self.get_file_info(dest_file)
        
        # Se arquivo destino não existe, atualiza
        if not dest_info:
            return True
            
        # Se tamanhos diferentes, atualiza
        if source_info['size'] != dest_info['size']:
            return True
            
        # Se hashes diferentes, atualiza
        # if source_info['hash'] != dest_info['hash']:
        #     return True
            
        # Se arquivo origem é mais recente, atualiza
        if source_info['mtime'] > dest_info['mtime']:
            return True
            
        return False

    def scan_directory(self, dir_path):
        """Escaneia diretório recursivamente e retorna lista de arquivos"""
        files_list = []
        for root, dirs, files in os.walk(dir_path):
            for file in files:
                full_path = os.path.join(root, file)
                # Obtem caminho relativo ao diretório base
                rel_path = os.path.relpath(full_path, os.path.dirname(dir_path))
                files_list.append(rel_path)
        return files_list

    def run(self):
        try:
            self.status_signal.emit("Lendo arquivo de configuração...")
            
            with open(self.config_file, 'r', encoding='utf-8') as f:
                lines = [line.strip() for line in f.readlines() if line.strip()]
            
            if len(lines) < 2:
                self.finished_signal.emit(False)
                return
            
            source_base_path = lines[0].strip()
            self.main_exe_name = lines[1].strip().lower()

            # >>>> Montar lista de arquivos para verificar <<<<
            all_files_to_check = []
            for item in lines[2:]:
                item = item.strip()
                if not item:
                    continue
                item_full = os.path.join(source_base_path, item)
                if os.path.isdir(item_full):
                    for root, _, files in os.walk(item_full):
                        for f in files:
                            full_path = os.path.join(root, f)
                            rel_path = os.path.relpath(full_path, source_base_path)
                            all_files_to_check.append(rel_path)
                else:
                    rel_path = os.path.relpath(item_full, source_base_path)
                    all_files_to_check.append(rel_path)

            total_files = len(all_files_to_check)

            if total_files <= 0:
                self.status_signal.emit("Nenhum arquivo encontrado para atualização.")
                self.finished_signal.emit(False)
                return

            updated_count = 0
            updated_main_exe = False

            last_int_pct = -1  # Variável para rastrear a última porcentagem inteira exibida

            for i, relative_path in enumerate(all_files_to_check):
                try:
                    source_file = os.path.join(source_base_path, relative_path)
                    dest_file = os.path.join(os.getcwd(), relative_path)

                    should_update = os.path.exists(source_file) and self.should_update_file(source_file, dest_file)

                    if should_update:
                        dest_dir = os.path.dirname(dest_file)
                        os.makedirs(dest_dir, exist_ok=True)
                        shutil.copy2(source_file, dest_file)
                        updated_count += 1
                        if os.path.basename(relative_path).lower() == self.main_exe_name:
                            updated_main_exe = True

                        # >>>> Emitir somente quando atualiza (arquivo copiado) <<<<
                        current_pct = ((i + 1) / total_files) * 100
                        current_int_pct = int(current_pct)
                        if current_int_pct > last_int_pct:
                            self.progress_signal.emit(current_int_pct)
                            last_int_pct = current_int_pct
                        self.log_signal.emit(f"{relative_path}")

                    else:
                        # >>>> Atualiza a barra mesmo quando não atualiza <<<<
                        current_pct = ((i + 1) / total_files) * 100
                        current_int_pct = int(current_pct)
                        if current_int_pct > last_int_pct:
                            # Não emite mensagem no log, só atualiza a barra

                            self.progress_signal.emit(current_int_pct)
                            last_int_pct = current_int_pct

                except Exception as e:
                    current_pct = ((i + 1) / total_files) * 100
                    current_int_pct = int(current_pct)
                    if current_int_pct > last_int_pct:
                        self.log_signal.emit(f"Erro: {relative_path} → {str(e)}")
                        self.progress_signal.emit(current_int_pct)
                        last_int_pct = current_int_pct

        except Exception as e:
            self.status_signal.emit(f"Erro crítico: {str(e)}")
            self.finished_signal.emit(False)
        finally:
            self.log_signal.emit(f"Atualizado!")
            self.progress_signal.emit(100)
            self.finished_signal.emit(True)



class AtuaExe(QWidget, Ui_AtuaExe):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.source_base_path, self.main_exe_name = self.ExeAndPath()
        self.update_worker = None  # Atributo para armazenar a referência da thread
        self.InitCheckFile()
        self.SetupInitial()
        self.t_log.clicked.connect(self.ToggleLog)
        self.AbreInterface = None
        self.AutoUpdateOnStartup()

    def SetupInitial(self):
        # Janela flutuante sem borda
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        # Aplica estilo global ao widget raiz
        self.setStyleSheet("background: transparent;")
        self.setupUi(self)
        # Remove bordas dos frames
        self.f_atualizacao.setFrameShape(QFrame.Shape.NoFrame)
        self.frame.setFrameShape(QFrame.Shape.NoFrame)
        self.frame.setStyleSheet("background: transparent;")
        self.text_log.hide()
        self.b_confirmar.setDisabled(True)
        self.b_confirmar.clicked.connect(self.b_confirmarClicked)
        self.setWindowIcon(QIcon(r"I:\Imobill Automacao\atuaexe\assets\icon.png"))

    def InitCheckFile(self):
        """Cria o arquivo .atua_execucao com 'FALSE' se não existir."""
        check_file = Path(".atua_execucao")
        if not check_file.exists():
            if os.path.exists(check_file) and sys.platform.startswith("win"):
                subprocess.run(["attrib", "-H", str(check_file)], check=False)
            with open(check_file, "w", encoding="utf-8") as f:
                f.write("FALSE")
                if sys.platform.startswith("win"):
                    subprocess.run(["attrib", "+H", str(check_file)], check=False)

    def ToggleLog(self):
        if self.text_log.isVisible():
            self.text_log.hide()
        else:
            self.text_log.show()

    def AutoUpdateOnStartup(self):
        try:
            """Executa atualização automaticamente ao iniciar, verificando .atua_execucao primeiro."""
            check_file = Path(".atua_execucao")
            
            # Verifica o estado do arquivo .atua_execucao
            if check_file.exists():
                try:
                    current_state = check_file.read_text(encoding="utf-8").strip().upper()
                    if current_state == "TRUE":
                        # Já foi atualizado → pular atualização e executar o programa principal
                        self.ExecuteMainProgram()
                        self.AbreInterface = False
                        return
                except Exception as e:
                    pass
            else:
                # Arquivo não existe → criar com FALSE e proceder com atualização
                if os.path.exists(check_file) and sys.platform.startswith("win"):
                    subprocess.run(["attrib", "-H", str(check_file)], check=False)
                with open(check_file, "w", encoding="utf-8") as f:
                    f.write("FALSE")
                    if sys.platform.startswith("win"):
                        subprocess.run(["attrib", "+H", str(check_file)], check=False)

            # --- Continua com a lógica original de atualização ---
            config_file = ".base_atualizacao"

            path_source_exe = os.path.join(self.source_base_path, self.main_exe_name)
            path_dest_exe = os.path.join(os.getcwd(), self.main_exe_name)

            compare = self.CompareExe(path_source_exe, path_dest_exe)

            if compare:
                # Zerar a barra de progresso no início
                if hasattr(self, 'pb_principal') and isinstance(self.pb_principal, QProgressBar):
                    self.pb_principal.setValue(0)
                
                # Configurar botão e progresso
                self.b_confirmar.setEnabled(False)
                self.b_confirmar.setText("Aguarde...")
                
                # Criar e armazenar a referência da thread
                self.update_worker = UpdateWorker(config_file, self.main_exe_name)
                self.update_worker.log_signal.connect(self.UpdateLog)
                self.update_worker.progress_signal.connect(self.UpdateProgress)
                self.update_worker.status_signal.connect(lambda msg: setattr(self, 'status_text', msg))
                self.update_worker.finished_signal.connect(self.UpdateFinished)
                self.update_worker.start()  # Inicia a thread
                self.AbreInterface = True
            else:
                if os.path.exists(check_file) and sys.platform.startswith("win"):
                    subprocess.run(["attrib", "-H", str(check_file)], check=False)
                with open(check_file, "w", encoding="utf-8") as f:
                    f.write("TRUE")
                if sys.platform.startswith("win"):
                    subprocess.run(["attrib", "+H", str(check_file)], check=False)
                self.ExecuteMainProgram()
                self.AbreInterface = False
                return
            
        except Exception as e:
            QMessageBox.critical(self, "Erro", f"Erro ao iniciar atualização: {str(e)}")
        # finally:
        #     sys.exit(0)

    def CompareExe(self, source_file, dest_file):
        """Verifica se o arquivo deve ser atualizado comparando informações"""
        source_info = self.GetFileInfo(source_file)
        dest_info = self.GetFileInfo(dest_file)
        # Se arquivo destino não existe, atualiza
        if not dest_info:
            return True
        # Se tamanhos diferentes, atualiza
        if source_info['size'] != dest_info['size']:
            return True
        # Se arquivo origem é mais recente, atualiza
        if source_info['mtime'] > dest_info['mtime']:
            return True
            
        return False

    def GetFileInfo(self, filepath):
        """Obtém informações do arquivo: tamanho, modificação, hash"""
        try:
            stat = os.stat(filepath)
            return {
                'size': stat.st_size,
                'mtime': stat.st_mtime,
            }
        except:
            return None

    def UpdateFinished(self, main_exe_updated):
        # Garantir que a thread termine antes de prosseguir
        if self.update_worker and self.update_worker.isRunning():
             self.update_worker.wait() # Aguarda a thread terminar

        if main_exe_updated:
            self.lb_atualizando.setText("Atualizado!")
            self.b_confirmar.setText("Confirmar")
            self.b_confirmar.setDisabled(False)
        else:
            # Opcional: Fechar o atualizador silenciosamente
            gc.collect()
            sys.exit(0)


    def UpdateLog(self, msg):
            self.text_log.append(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

    def UpdateProgress(self, pct):
        if hasattr(self, 'pb_principal') and isinstance(self.pb_principal, QProgressBar):
            self.pb_principal.setValue(max(0, min(100, pct)))

    def WaitForExeStart(self, exe_name: str, timeout: int):
        """Espera até que o executável esteja rodando."""
        for _ in range(timeout):
            for proc in psutil.process_iter(['pid', 'name']):
                try:
                    if proc.info['name'].lower() == exe_name.lower():
                        return True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            time.sleep(1)
        return False

    def ExecuteMainProgram(self):
        """Executa o programa principal e fecha o atualizador"""
        try:
            if self.main_exe_name:
                # Caminho completo para o executável principal
                main_exe_path = os.path.join(os.getcwd(), self.main_exe_name)
                if os.path.exists(main_exe_path):
                    # Executa o programa principal SEM esperar que ele termine
                    subprocess.Popen([main_exe_path], creationflags=0x08000000, stdout=subprocess.DEVNULL, 
                                     stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, close_fds=True)
                    if self.WaitForExeStart(self.main_exe_name, timeout=30):
                        # self.setHidden(True)
                        # # Fecha a janela primeiro
                        # self.close()
                        # # Processa eventos
                        # self.app.processEvents()
                        # # Fecha o app
                        # self.app.quit()
                        # # Fecha o processo
                        sys.exit(0)
                else:
                    QMessageBox.critical(None, "Erro", f"Executável principal não encontrado:\n{main_exe_path}")
                    sys.exit(1)
            else:
                QMessageBox.critical(None, "Erro", "Nome do executável principal não definido.")
                sys.exit(1)
        except FileNotFoundError:
            sys.exit(1)
        except PermissionError:
            sys.exit(1)
        except Exception as e:
            sys.exit(1)

    def ExeAndPath(self):
        try:
            config_file = ".base_atualizacao"
            with open(config_file, 'r', encoding='utf-8') as f:
                lines = [line.strip() for line in f.readlines() if line.strip()]
            
            if len(lines) < 2:
                if os.path.exists(config_file) and sys.platform.startswith("win"):
                    subprocess.run(["attrib", "-H", str(config_file)], check=False)
                with open(config_file, "w", encoding="utf-8") as f:
                    f.write("TRUE")
                    if sys.platform.startswith("win"):
                        subprocess.run(["attrib", "+H", str(config_file)], check=False)
                # Arquivo inválido, executa o programa principal
                self.ExecuteMainProgram()
                return
            path_source = lines[0].strip()
            main_exe_name = lines[1].strip()
            # Segunda linha contém o nome do executável principal
            return path_source, main_exe_name
            
        except Exception as e:
            self.ExecuteMainProgram()
            return

    def b_confirmarClicked(self):
        """Atualiza o estado de .atua_execucao conforme o diagrama:
        - Se está TRUE → escreve FALSE (já foi atualizado, confirma e reinicia normal)
        - Se está FALSE → escreve TRUE (confirma que ainda não foi atualizado — útil para debug ou reexecução)
        - Não executa atualização aqui.
        """
        check_file = Path(".atua_execucao")

        try:
            current = check_file.read_text(encoding="utf-8").strip().upper()
        except Exception as e:
            QMessageBox.critical(self, "Erro", f"Não foi possível ler .atua_execucao:\n{e}")
            return

        if current == "FALSE":
            if os.path.exists(check_file) and sys.platform.startswith("win"):
                subprocess.run(["attrib", "-H", str(check_file)], check=False)
            # Ainda não foi atualizado → mudar flag para TRUE e não executar
            with open(check_file, "w", encoding="utf-8") as f:
                f.write("TRUE")
                if sys.platform.startswith("win"):
                    subprocess.run(["attrib", "+H", str(check_file)], check=False)
            self.b_confirmar.setDisabled(True)
            self.ExecuteMainProgram()
            gc.collect()
            sys.exit(0)
        else:
            QMessageBox.warning(self, "Aviso", "Valor inválido em .at_execcao: esperado TRUE/FALSE.")
            return

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = AtuaExe(app)
    if window.AbreInterface:
        window.show()
    app.main_window = window
    exit_code = app.exec()
    sys.exit(exit_code)