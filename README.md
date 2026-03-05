# AtuaExe - Documentação Completa

## O que é
Atualizador automático para aplicações Windows desenvolvido em Python com PyQt6.

## Funcionamento Principal
O AtuaExe segue um ciclo de verificação e atualização baseado em flags:

### Fluxo de Execução
1. AtuaExe inicia
2. Lê .atua_execucao
3. Se conteúdo = "TRUE":
   → Executa aplicativo principal
   → Fecha atualizador
4. Se conteúdo = "FALSE":
   → Lê .base_atualizacao
   → Compara executável principal
   → Atualiza arquivos se necessário
   → Executa aplicativo principal
   → Fecha atualizador

## Arquivos de Controle
### .atua_execucao
- Arquivo de estado com dois valores possíveis:
  - `FALSE` = Aplicativo principal ainda não foi atualizado
  - `TRUE` = Atualização já realizada, pode executar aplicativo
### .base_atualizacao
Arquivo de configuração com formato:
C:\caminho\origem\arquivos    # Caminho base
aplicativo.exe               # Nome executável principal
pasta1                       # Itens para verificar/atualizar
arquivo.dll
pasta2\arquivo.txt


## Comparação de Arquivos
- Compara por tamanho e data de modificação
- Não calcula hash (mais rápido)
- Atualiza se:
  - Arquivo não existe no destino
  - Tamanho diferente
  - Data de modificação mais recente na origem

## Características Técnicas
- Interface gráfica PyQt6
- Thread separada para atualização (não trava interface)
- Oculta arquivos de controle no Windows
- Tratamento de permissões e bloqueios
- Retry automático em caso de erro
- Empacotável com PyInstaller (--onefile ou --onedir)

## Segurança
- Arquivos de controle ocultos automaticamente (attrib +H)
- Tratamento de permissões e bloqueios de arquivo
- Comparação eficiente sem cálculo de hash desnecessário

## Integração
- Compatível com PyInstaller
- Sistema de flags evita loops infinitos
- Pode ser executado automaticamente pelo aplicativo principal
- Logs detalhados para troubleshooting

## Limitações
- Requer permissões de escrita no diretório
- Depende do sistema de arquivos Windows para ocultação
- Não suporta rollback automático

## Executável Principal
- Deverá conter a seguinte implementação para a chamada do atua.exe:
```
class App():
    def __init__(self):
        self.UPDATER_EXE = "atua.exe"
        self.CheckForUpdates()

    def ShowInterface(self):
        app = QApplication(sys.argv)
        window = MainWindow(AppConfig=self)
        window.show()
        sys.exit(app.exec())

    def CheckForUpdates(self):
        if not getattr(sys, "frozen", False):
            return
        base_dir = os.path.dirname(os.path.abspath(sys.executable))
        check_file = Path(".atua_execucao")
        flag_value = "FALSE"
        if check_file.exists():
            try:
                flag_value = check_file.read_text(encoding="utf-8").strip().upper()
            except Exception as e:
                flag_value = "FALSE"
        if flag_value == "FALSE":
            try:
                updater_path = os.path.join(base_dir, self.UPDATER_EXE)
                if os.path.exists(updater_path):
                    subprocess.Popen([updater_path], creationflags=0x08000000, stdout=subprocess.DEVNULL, 
                                     stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, close_fds=True)
                    sys.exit(0)
            except Exception as e:
                pass

if __name__ == "__main__":
    App().ShowInterface()
```

- Deverá conter o reset da flag na execução do programa principal:
```
    def resetAtuaExecucao():
        EXECUCAO = Path(".atua_execucao")
        if os.path.exists(EXECUCAO) and sys.platform.startswith("win"):
            subprocess.run(["attrib", "-H", str(EXECUCAO)], check=False)
        EXECUCAO.write_text("FALSE", encoding="utf-8")
        if sys.platform.startswith("win"):
            subprocess.run(["attrib", "+H", str(EXECUCAO)], check=False)
```