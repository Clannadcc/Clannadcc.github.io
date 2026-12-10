---
title: "How to use chatgpt to generate dialgram"
date: 2023-11-17 14:07:02
updated: 2023-11-17 14:07:02
tags:
  - "chatgpt, diagram"
comments: true
---

<p>use gpt4 to generate diagram in 10 seconds, mermaid, plantUML, and other powerful visualization language</p>
<hr>
<h1 id="mermaid"><a href="#mermaid" class="headerlink" title="mermaid"></a>mermaid</h1><ol>
<li>use gpt4 generate a <code>calculator</code></li>
<li>ask gpt4 for mermaid code using <code>please generate UML class in mermaid syntax</code></li>
<li>ask gpt4 for mermaid code using <code>please generate flow chat for print_hello function</code></li>
</ol>
<h1 id="PlantUML"><a href="#PlantUML" class="headerlink" title="PlantUML"></a>PlantUML</h1><p>ask cursor or chatgpt to generate plantuml code for the graph using <code>gernate plantUML for this file</code> or <code>使用plantUML语法画出__init__函数的流程图</code>  or <code>draw sequence dialgram in plantuml</code>and then use online visualization at <a href="http://www.plantuml.com/plantuml/uml/JP1HJiCm38RVSueyUjhO0NX0Gzm03X2vZbUofaaLfqY0k3isAzhU_lpwFjljIJgslixPKKOH__Bilzt3o3qGWbIQmZdkt3w4L58F0NRknstewvknUovK8yCiuy4lBOM9FrM8_DTIMjwvtKasahjvrmJA3gb4m1WRY-Wp9-bSO42QSXsrG29UbFIF7gxMmTzmORKZTjJSc3vWMC-IljXmgs-xBrABRSuLeu0OK8UBthhEYu16QwGtC_G_78zFsxdRoxxuFzeiT-AYRlu5">online generator</a></p>
<figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br><span class="line">6</span><br><span class="line">7</span><br><span class="line">8</span><br><span class="line">9</span><br><span class="line">10</span><br><span class="line">11</span><br><span class="line">12</span><br><span class="line">13</span><br><span class="line">14</span><br><span class="line">15</span><br><span class="line">16</span><br><span class="line">17</span><br><span class="line">18</span><br><span class="line">19</span><br><span class="line">20</span><br><span class="line">21</span><br><span class="line">22</span><br><span class="line">23</span><br><span class="line">24</span><br><span class="line">25</span><br><span class="line">26</span><br><span class="line">27</span><br><span class="line">28</span><br><span class="line">29</span><br></pre></td><td class="code"><pre><span class="line">@startuml  </span><br><span class="line">class CA &#123;  </span><br><span class="line">-get_ca(sock_fd)  </span><br><span class="line">+__init__()  </span><br><span class="line">&#125;  </span><br><span class="line">  </span><br><span class="line">class RSA &#123;  </span><br><span class="line">+encode(msg, pri_key)  </span><br><span class="line">+decode(cipher)  </span><br><span class="line">&#125;  </span><br><span class="line">  </span><br><span class="line">class socket &#123;  </span><br><span class="line">+socket()  </span><br><span class="line">+bind(address)  </span><br><span class="line">+listen(backlog)  </span><br><span class="line">+accept() : (socket, address)  </span><br><span class="line">+send(data)  </span><br><span class="line">+recv(bufsize) : data  </span><br><span class="line">&#125;  </span><br><span class="line">  </span><br><span class="line">class json &#123;  </span><br><span class="line">+loads(s) : obj  </span><br><span class="line">+dumps(obj) : str  </span><br><span class="line">&#125;  </span><br><span class="line">  </span><br><span class="line">CA ..&gt; socket  </span><br><span class="line">CA ..&gt; RSA  </span><br><span class="line">CA ..&gt; json  </span><br><span class="line">@enduml</span><br></pre></td></tr></table></figure>

<h2 id="类图"><a href="#类图" class="headerlink" title="类图"></a>类图</h2><p>![[Pasted image 20230508233225.png]]</p>
<h2 id="流程图"><a href="#流程图" class="headerlink" title="流程图"></a>流程图</h2><p>![[Pasted image 20230508234308.png]]</p>
<p>![[Pasted image 20230508232846.png]]</p>
<figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br><span class="line">6</span><br><span class="line">7</span><br><span class="line">8</span><br><span class="line">9</span><br><span class="line">10</span><br><span class="line">11</span><br><span class="line">12</span><br><span class="line">13</span><br></pre></td><td class="code"><pre><span class="line">@startuml</span><br><span class="line">start</span><br><span class="line">if (condition1) then (yes)</span><br><span class="line">  :Action 1;</span><br><span class="line">else (no)</span><br><span class="line">  if (condition2) then (yes)</span><br><span class="line">    :Action 2;</span><br><span class="line">  else (no)</span><br><span class="line">    :Action 3;</span><br><span class="line">  endif</span><br><span class="line">endif</span><br><span class="line">stop</span><br><span class="line">@enduml</span><br></pre></td></tr></table></figure>

<h2 id="时序图"><a href="#时序图" class="headerlink" title="时序图"></a>时序图</h2><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br><span class="line">6</span><br><span class="line">7</span><br><span class="line">8</span><br><span class="line">9</span><br><span class="line">10</span><br><span class="line">11</span><br><span class="line">12</span><br><span class="line">13</span><br><span class="line">14</span><br><span class="line">15</span><br><span class="line">16</span><br><span class="line">17</span><br><span class="line">18</span><br><span class="line">19</span><br><span class="line">20</span><br><span class="line">21</span><br><span class="line">22</span><br><span class="line">23</span><br></pre></td><td class="code"><pre><span class="line">@startuml</span><br><span class="line">title &quot;get_ca Sequence Diagram&quot;</span><br><span class="line"></span><br><span class="line">actor Client</span><br><span class="line">Client -&gt; CA : sock_fd</span><br><span class="line"></span><br><span class="line">activate CA</span><br><span class="line">activate sock_fd</span><br><span class="line"></span><br><span class="line">Client -&gt; sock_fd : request data</span><br><span class="line">sock_fd -&gt; CA : recv_data(request)</span><br><span class="line"></span><br><span class="line">CA -&gt; CA : generate certificate info</span><br><span class="line">CA -&gt; RSA : rsa.encode(j_certi_info, pri_key)</span><br><span class="line">RSA -&gt; RSA : encryption</span><br><span class="line">RSA --&gt; CA : encoded message</span><br><span class="line">CA -&gt; sock_fd : send_data(encoded)</span><br><span class="line"></span><br><span class="line">sock_fd -&gt; Client : certificate info</span><br><span class="line"></span><br><span class="line">deactivate CA</span><br><span class="line">deactivate sock_fd</span><br><span class="line">@enduml</span><br></pre></td></tr></table></figure>

<p>![[Pasted image 20230508233439.png]]</p>
<h2 id="ER图"><a href="#ER图" class="headerlink" title="ER图"></a>ER图</h2><figure class="highlight plaintext"><table><tr><td class="gutter"><pre><span class="line">1</span><br><span class="line">2</span><br><span class="line">3</span><br><span class="line">4</span><br><span class="line">5</span><br><span class="line">6</span><br><span class="line">7</span><br><span class="line">8</span><br><span class="line">9</span><br><span class="line">10</span><br><span class="line">11</span><br><span class="line">12</span><br><span class="line">13</span><br><span class="line">14</span><br><span class="line">15</span><br><span class="line">16</span><br><span class="line">17</span><br><span class="line">18</span><br><span class="line">19</span><br><span class="line">20</span><br><span class="line">21</span><br><span class="line">22</span><br><span class="line">23</span><br><span class="line">24</span><br><span class="line">25</span><br><span class="line">26</span><br><span class="line">27</span><br><span class="line">28</span><br><span class="line">29</span><br><span class="line">30</span><br></pre></td><td class="code"><pre><span class="line">@startuml</span><br><span class="line">entity area &#123;</span><br><span class="line">  + areaId [PK]</span><br><span class="line">  --</span><br><span class="line">  areaCode</span><br><span class="line">  areaName</span><br><span class="line">  level</span><br><span class="line">  cityCode</span><br><span class="line">  center</span><br><span class="line">  parentId</span><br><span class="line">&#125;</span><br><span class="line"></span><br><span class="line">entity customization &#123;</span><br><span class="line">  + id [PK]</span><br><span class="line">  --</span><br><span class="line">  uid</span><br><span class="line">  start_areaName</span><br><span class="line">  end_areaName</span><br><span class="line">  start_date</span><br><span class="line">  days</span><br><span class="line">  number</span><br><span class="line">  percapita_consumption</span><br><span class="line">  person_name</span><br><span class="line">  phone</span><br><span class="line">  remarks</span><br><span class="line">  status</span><br><span class="line">&#125;</span><br><span class="line"></span><br><span class="line">area ||--o&#123; customization</span><br><span class="line">@enduml</span><br></pre></td></tr></table></figure>

<p>![[Pasted image 20230513181253.png]]</p>
<h1 id="Graphviz"><a href="#Graphviz" class="headerlink" title="Graphviz"></a>Graphviz</h1><h1 id="Example"><a href="#Example" class="headerlink" title="Example"></a>Example</h1><pre class="mermaid">graph LR
A[Packet Sniffer] --> B[Capture Packets];
B --> C{Packet Type}
C -- IP --> D{Protocol}
C -- TCP --> E{Flags}
E -- FIN --> F[FIN Scan Detection]
E -- NULL --> G[NULL Scan Detection]
E -- XMAS --> H[XMAS Scan Detection]
D -- HTTP --> I[HTTP Check]
D -- FTP --> J[FTP Check]
D -- SSH --> K[SSH Check]
D -- Telnet --> L[Telnet Check]
D -- DNS --> M[DNS Check]
D -- SMTP --> N[SMTP Check]</pre>

<pre class="mermaid">classDiagram
    class CA{
        +__init__()
        +get_ca(sock_fd)
    }
    class RSA{
        +encode(data, key)
        +decode(data, key)
    }
    class socket{
        +socket()
        +bind(address)
        +listen(backlog)
        +accept()
        +send(data)
        +recv(bufsize)
        +close()
    }
    class json{
        +loads(s)
        +dumps(obj)
    }
    class datetime{
        +date(year, month, day)
    }
    class struct{
        +pack(format, v1, v2, ...)
        +unpack(format, buffer)
        +calcsize(format)
    }
    class bytes{
        +bytes(string, encoding)
    }
    class str{
        +split(sep)
    }
    class int{
        +__mod__(other)
        +__floordiv__(other)
    }
    class print{
        +print(*objects, sep=' ', end='\n', file=sys.stdout, flush=False)
    }
    class sys{
        +stdout
    }
    CA --> RSA
    CA --> socket
    CA --> json
    CA --> datetime
    CA --> struct
    CA --> bytes
    CA --> str
    CA --> int
    CA --> print
    print --> sys</pre>

<pre class="mermaid">classDiagram
    class Response {
        << (D,green) Response >>
        - max_rtt: any
        - min_rtt: any
        - avg_rtt: any
        - packet_lost: any
        - ret_code: any
        - messages: any[]
        - packet_size: any
        - timeout: any
        - dest: any
        - dest_ip: any
        + __init__()
        + __str__(): str
        + to_dict(): dict
        + is_reached(): bool
        + print_messages()
    }</pre>

<pre class="mermaid">graph TD
    Start[Start] --> A(Call print_messages)
    A --> B{Any messages?}
    B -- Yes --> C(Loop through messages)
    C --> D(Print message)
    D --> B
    B -- No --> End[End]</pre>

<pre class="mermaid">graph TD;
    A(input string s) --get frequency of each character--> B(freqs)
    B --calculate entropy for each character frequency--> C(entropy)
    C --sum entropy values for all characters--> D(final entropy value)
    D --return final entropy value--> E(output entropy)</pre>

<pre class="mermaid">
graph TD
A[num1] -->|operator| B(operator)
C[num2] -->|operator| B(operator)
B(operator) -->|result| D[result]</pre>

<pre class="mermaid">classDiagram
class Ping {
+timeout : int
+packet_size : int
+own_id : Type[int, None]
+udp : bool
+bind : Type[None, tuple]
+quiet : bool
-max_wait : int
-seq_number : int
+_to_ip(addr: str) : str
+_is_valid_ip(addr: str) : bool
+_checksum(source_string: str) : str
+__init__(timeout: int, packet_size: int, own_id: Type[int, None], udp: bool, bind: Type[None, tuple], quiet: bool) : None
}</pre>

<pre class="mermaid">classDiagram
    class Response {
        << (D,green) Response >>
        - max_rtt: any
        - min_rtt: any
        - avg_rtt: any
        - packet_lost: any
        - ret_code: any
        - messages: any[]
        - packet_size: any
        - timeout: any
        - dest: any
        - dest_ip: any
        + __init__()
        + __str__(): str
        + to_dict(): dict
        + is_reached(): bool
        + print_messages()
    }</pre>

<pre class="mermaid">classDiagram
    class QMainWindow{
        +__init__()
    }
    
    QMainWindow <|-- MainWindow
    
    class Ui_MainWindow {
        +setupUi()
    }
    
    MainWindow *-- Ui_MainWindow

    class Settings

    MainWindow *-- Settings
    
    class UIFunctions {
        +selectMenu()
        +resetStyle()
        +toggleMenu()
        +toggleLeftBox()
        +toggleRightBox()
        +resize_grips()
        +uiDefinitions()
        +theme()
    }
    
    MainWindow *-- UIFunctions
    
    class AppFunctions {
        +setThemeHack()
    }
    
    MainWindow *-- AppFunctions</pre>
<pre class="mermaid">classDiagram
    class Packet {
        <<Data Type>>
        -srcIP: str
        -protocol: int
        -rawData: str
        -flags: int
        +Packet(in_packet: scapy.layers.l2.Ether): void
    }
    class Main {
        <<Controller>>
        -scan_check(in_packet: Packet): str
    }
    Packet -- Main</pre>


<pre class="mermaid">graph TD
A(Start) --> B{Packet Captured?}
B -->|Yes| C(Extract Payload)
C --> D{Signature Matched?}
D -->|Yes| E(Generate Alert)
D -->|No| C
B -->|No| A</pre>


<pre class="mermaid">classDiagram
    class AES{
        - KEY : String
        - MIX_COLUMN_MATRIX : List[List[int]]
        - INV_MIX_COLUMN_MATRIX : List[List[int]]
        - RCON : List[int]
        - w_key : List[int]
        - SBOX : Tuple[int, ...]
        + encrypt(plaintext : bytes) : bytes
        + decrypt(ciphertext : bytes) : bytes
        - _expand_key() : None
        - _sub_bytes(state : List[int]) : List[int]
        - _shift_rows(state : List[int]) : List[int]
        - _mix_columns(state : List[int], matrix : List[List[int]]) : List[int]
        - _add_round_key(state : List[int], round_key : List[int]) : List[int]
        - _inv_sub_bytes(state : List[int]) : List[int]
        - _inv_shift_rows(state : List[int]) : List[int]
        - _inv_mix_columns(state : List[int]) : List[int]
    }</pre>
<pre class="mermaid">classDiagram
    class Client
    class RSA
    class AES
    class Socket
    class datetime
    class json
    class struct
    class bytes
    class str

    Client --|> RSA
    Client --|> AES
    Client --|> Socket
    Client --> bytes
    Client --> str
    RSA --> datetime
    RSA --> json
    RSA --> bytes
    RSA --> str
    AES --> bytes
    AES --> str
    Socket --> struct</pre>

<pre class="mermaid">classDiagram
    class Client
    class RSA
    class AES
    class Socket
    class datetime
    class json
    class struct
    class bytes
    class str

    Client --|> RSA
    Client --|> AES
    Client --|> Socket
    Client --> bytes
    Client --> str
    RSA --> datetime
    RSA --> json
    RSA --> bytes
    RSA --> str
    AES --> bytes
    AES --> str
    Socket --> struct</pre>

<pre class="mermaid">classDiagram
    class CA {
        -port: int
        -BUF_SIZE: int
        +send_data(sock, data)
        +recv_data(sock)
        +str2utf8(data)
        +utf82str(data)
        +get_ca(sock_fd)
    }
    class RSA {
        +encode(data, key)
        +decode(data, key)
    }
    class datetime {
        +date(year, month, day)
    }

    class socket
    class json
    class struct

    CA --> RSA : uses
    CA --> datetime : uses
    CA --> socket : uses
    CA --> json : uses
    CA --> struct : uses</pre>



<script src="/mermaid/mermaid.min.js"></script>
<script>mermaid.initialize({startOnLoad:true,theme:'default',flowchart:{useMaxWidth:false,htmlLabels:true}});</script>

