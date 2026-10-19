# Hiểu Agile từ đầu và áp dụng vào AI Meeting Assistant

Cập nhật: 17/10/2026. Trạng thái: **Tài liệu giải thích nghiệp vụ và đặc tả sản phẩm đề xuất; chưa triển khai các profile chuyên biệt**.

Tài liệu dành cho cả người chưa biết Agile và người phát triển AI Meeting Assistant. Đọc theo thứ tự: hiểu Agile và chu trình làm việc trước; hiểu lý do có nhiều cuộc họp; sau đó mới thiết kế cách trợ lý AI hỗ trợ từng ngữ cảnh.

- **Phần I:** giải thích bằng ngôn ngữ đời thường, một ví dụ xuyên suốt và chu trình hai tuần minh họa.
- **Phần II:** áp dụng vào sản phẩm: mỗi loại họp cần ghi gì, tóm tắt gì và kiểm tra gì; tiếp đó là thiết kế kỹ thuật.

Ví dụ minh họa xuyên suốt là một nhóm làm website đặt lịch khám. Đây là tình huống giả lập để học khái niệm. AI Meeting Assistant đóng vai trò trợ lý ghi nhận cuộc họp của nhóm đó; không tự quyết định thay nhóm.

## Phần I — Hiểu Agile trước khi thiết kế tính năng

### I.1. Agile là gì? Vì sao người ta cần nó?

Khi bắt đầu một sản phẩm, nhóm thường chưa biết hết người dùng cần gì và cách làm nào phù hợp. Sau khi dùng thử, người dùng có thể phát hiện một nhu cầu khác với dự đoán ban đầu.

**Agile là cách tư duy và làm việc giúp nhóm tạo ra giá trị qua những bước nhỏ, thường xuyên kiểm tra kết quả và điều chỉnh từ phản hồi.** Nhóm vẫn có mục tiêu và kế hoạch; kế hoạch được cập nhật khi có thông tin mới.

Ví dụ: nhóm muốn làm website đặt lịch khám. Thay vì chờ có đủ đặt lịch, thanh toán, quản lý hồ sơ và nhắc lịch mới cho dùng thử, nhóm hoàn thiện một phần nhỏ: chọn bác sĩ và gửi yêu cầu đặt lịch. Khi thử, lễ tân nhận ra cần nhìn được khung giờ trống. Nhóm dùng phản hồi đó để quyết định bước tiếp theo.

Những ý tưởng về giao giá trị sớm, phản hồi, thích ứng và cải tiến thường xuyên được nêu trong [các nguyên tắc Agile](https://agilemanifesto.org/principles.html).

![Minh họa Agile bằng ví dụ đặt lịch khám: chọn nhu cầu, làm phần nhỏ, cho dùng thử và điều chỉnh](../asset/agile-explained-illustration.png)

*Hình 1. Agile qua một ví dụ đời thường: nhóm làm phần sản phẩm sử dụng được, nhận góp ý và điều chỉnh ưu tiên. Bốn ô là cách minh họa, không phải bốn giai đoạn bắt buộc của Agile. Nguồn: ảnh tạo bằng AI phục vụ giải thích trong báo cáo.*

### I.2. Bốn ưu tiên cốt lõi, diễn giải dễ hiểu

| Giá trị được diễn giải từ Agile Manifesto | Hiểu trong công việc hằng ngày |
| --- | --- |
| Đặt con người và trao đổi lên trước việc bám cứng quy trình/công cụ | Nếu yêu cầu chưa rõ, cùng nói chuyện để hiểu thay vì chỉ chuyển một thẻ công việc |
| Coi trọng sản phẩm hoạt động hơn việc chỉ có tài liệu đầy đủ | Có bản đặt lịch dùng thử được giúp kiểm tra nhu cầu thực tế |
| Coi trọng hợp tác với khách hàng | Hỏi lễ tân và người đặt khám xem cách làm có hữu ích không |
| Sẵn sàng điều chỉnh khi hoàn cảnh thay đổi | Sắp lại việc ưu tiên khi phát hiện thiếu thông tin giờ trống |

Đây là cách diễn giải, không phải bản dịch trích nguyên văn. Quy trình, công cụ, tài liệu, hợp đồng và kế hoạch vẫn có giá trị; Agile nhấn mạnh cách cân bằng ưu tiên. [Agile Manifesto](https://agilemanifesto.org/)

### I.3. Agile, Scrum, Sprint và cuộc họp khác nhau thế nào?

- **Agile:** tư duy và nguyên tắc chung.
- **Scrum:** một khung làm việc cụ thể phù hợp với tư duy đó; tài liệu chọn khung này để giải thích chu trình.
- **Sprint:** một khoảng làm việc ngắn có độ dài cố định, tối đa một tháng trong Scrum. Ví dụ ở đây chọn hai tuần; Agile không bắt buộc mọi nhóm phải dùng Sprint hai tuần.
- **Cuộc họp trong Sprint:** thời điểm nhóm cùng lên kế hoạch, phối hợp hoặc xem lại kết quả. Cuộc họp giúp công việc diễn ra, không thay thế việc thực hiện sản phẩm.

Agile không quy định một danh sách “các giai đoạn” duy nhất cho mọi dự án. Khi nói chu trình ở đây, ta đang dùng cách tổ chức của Scrum. [Scrum Guide 2020](https://scrumguides.org/scrum-guide.html), [Scrum.org: Sprint là gì?](https://www.scrum.org/resources/what-is-a-sprint-in-scrum)

### I.4. Ai tham gia và họ quan tâm điều gì?

| Người/vai trò | Cách hiểu cho người mới | Trong ví dụ đặt lịch |
| --- | --- | --- |
| Product Owner | Giữ mục tiêu và thứ tự ưu tiên để sản phẩm có giá trị | Cân nhắc nên ưu tiên giờ trống hay thanh toán |
| Developers | Những người cùng tạo ra phần sản phẩm sử dụng được; gồm các chuyên môn cần thiết | Thiết kế, xây dựng, kiểm tra luồng đặt lịch |
| Scrum Master | Giúp nhóm hiểu và thực hành Scrum hiệu quả | Hỗ trợ tháo trở ngại trong cách phối hợp |
| Stakeholder — người liên quan | Người dùng, khách hàng hoặc bên có quan tâm đến kết quả | Lễ tân, đại diện phòng khám, người đặt khám |

Ba trách nhiệm đầu thuộc Scrum Team; stakeholder không phải một trách nhiệm thứ tư trong nhóm. Bảng trên chỉ diễn giải ngắn, không thay thế định nghĩa đầy đủ trong [Scrum Guide](https://scrumguides.org/scrum-guide.html). AI hỗ trợ ghi nhận ý kiến, không tự nhận thẩm quyền của các vai trò này.

### I.5. Các khái niệm sẽ xuất hiện trong cuộc họp

| Thuật ngữ | Nghĩa dễ hiểu | Ví dụ |
| --- | --- | --- |
| Product Goal | Mục tiêu dài hơn của sản phẩm | Giúp bệnh nhân đặt lịch mà không phải gọi điện |
| Product Backlog | Danh sách nhu cầu/công việc của sản phẩm, có thứ tự ưu tiên và tiếp tục thay đổi | Xem giờ trống, đặt lịch, nhắc lịch |
| Backlog item | Một mục trong danh sách đó | Hiển thị giờ trống theo bác sĩ |
| Sprint Goal | Mục tiêu chung của vòng làm việc hiện tại | Người dùng chọn được một giờ khám còn trống |
| Sprint Backlog | Mục tiêu Sprint, các mục đã chọn và kế hoạch thực hiện | Luồng chọn bác sĩ/giờ khám và kế hoạch xây dựng, kiểm tra |
| Increment | Phần sản phẩm đã đáp ứng chuẩn hoàn thành và sử dụng được | Luồng chọn giờ hoạt động và tích hợp với phần đã có |
| Definition of Done | Chuẩn chung để công nhận một phần sản phẩm hoàn thành | Đáp ứng các yêu cầu chất lượng nhóm thống nhất |
| Acceptance criteria | Điều kiện riêng để kiểm tra một nhu cầu | Không cho chọn giờ đã hết chỗ |
| Blocker/impediment | Trở ngại đang cản công việc | Chưa có dữ liệu lịch bác sĩ |
| Action item | Việc cần thực hiện sau trao đổi | Liên hệ phòng khám để xác nhận dữ liệu lịch |

User story, acceptance criteria, story point và action item là những cách thực hành/biểu diễn hữu ích có thể gặp; không phải tất cả đều là thành phần bắt buộc của Scrum. Story point, nếu nhóm dùng, là đơn vị ước lượng tương đối, không mặc định bằng số giờ/ngày. Các thuật ngữ Scrum cốt lõi được diễn giải từ [Scrum.org: Scrum Glossary](https://www.scrum.org/resources/scrum-glossary).

### I.6. Chu trình làm việc diễn ra như thế nào?

Sơ đồ dưới là cách kể đơn giản để dễ hình dung. Tìm hiểu nhu cầu và làm rõ backlog tiếp tục diễn ra khi cần; chúng không bị khóa vào một “giai đoạn đầu” chỉ làm một lần.

![Chu trình Scrum: Planning, thực hiện và kiểm tra với Daily, Review, Retrospective và refinement khi cần](../asset/scrum-cycle-illustration.png)

*Hình 2. Chu trình Scrum với Sprint hai tuần minh họa. Daily hỗ trợ việc thực hiện; refinement diễn ra khi cần, kể cả trong Sprint. Review tập trung vào kết quả sản phẩm; Retro tập trung vào cách làm việc. Các số trên hình là vị trí minh họa, không phải bốn sự kiện Scrum: “Thực hiện & kiểm tra” là công việc, còn Sprint là khung thời gian. Nguồn: ảnh tạo bằng AI, dựa trên phần giải thích và nguồn Scrum đã dẫn trong tài liệu.*

<details>
<summary>Xem thêm sơ đồ luồng ở dạng Mermaid</summary>

```mermaid
flowchart TD
    A[Hiểu nhu cầu và sắp thứ tự ưu tiên] --> B[Bắt đầu Sprint: cùng lập kế hoạch]
    B --> C[Thực hiện sản phẩm và kiểm tra liên tục]
    C --> D[Daily: xem tiến độ và điều chỉnh phối hợp]
    D --> C
    C --> E[Review: cùng xem kết quả và phản hồi sản phẩm]
    E --> F[Retro: nhìn lại cách làm và chọn cải tiến]
    F --> B
    E --> A
    C -. Làm rõ nhu cầu khi cần .-> G[Backlog Refinement]
    G -. Bổ sung hiểu biết .-> A
```

</details>

**Bước 1 — Hiểu nhu cầu và sắp ưu tiên.** Nhóm hỏi người dùng đang gặp vấn đề gì, đưa nhu cầu vào backlog và làm rõ phần cần thiết. Ví dụ, lễ tân muốn giảm việc gọi lại xác nhận giờ. Khi có buổi refinement, mọi người có thể hỏi “giờ trống tính theo bác sĩ hay phòng khám?”. Kết quả là nhu cầu rõ hơn, chưa có nghĩa nhóm đã chọn làm ngay.

**Bước 2 — Cùng lập kế hoạch cho Sprint.** Trong Planning, nhóm thống nhất giá trị muốn tạo, chọn công việc phù hợp và cách thực hiện. Ví dụ chọn mục tiêu “bệnh nhân chọn được giờ còn trống”; thanh toán để sau. [Sprint Planning](https://www.scrum.org/resources/what-is-sprint-planning)

**Bước 3 — Thực hiện và phối hợp hằng ngày.** Nhóm xây dựng và kiểm tra tính năng. Trong Daily, Developers cùng xem có đang tiến tới mục tiêu không và cần điều chỉnh gì. Ví dụ thiếu lịch bác sĩ khiến luồng bị chặn nên cần phối hợp lấy dữ liệu. Daily tối đa 15 phút, không bắt buộc đi lần lượt ba câu “hôm qua/hôm nay/trở ngại”. [Daily Scrum](https://www.scrum.org/resources/what-is-a-daily-scrum)

**Bước 4 — Cùng người liên quan xem kết quả sản phẩm.** Trong Review, nhóm và người liên quan xem kết quả và cân nhắc bước tiếp. Ví dụ lễ tân dùng thử rồi nhận xét cần phân biệt lịch đã giữ chỗ với lịch đã xác nhận. Đây là phản hồi sản phẩm, chưa tự động là công việc đã được giao. [Sprint Review](https://www.scrum.org/node/69420)

**Bước 5 — Nhìn lại cách làm việc.** Trong Retro, nhóm xem phối hợp, công cụ và quy trình có gì nên cải thiện. Ví dụ dữ liệu mẫu được chuẩn bị quá muộn; nhóm chọn chuẩn bị sớm hơn trong vòng tới. Retro hướng tới cách làm, khác với Review hướng tới kết quả và hướng sản phẩm. [Sprint Retrospective](https://resources.scrumalliance.org/Article/sprint-retrospective/)

Sau đó vòng tiếp theo bắt đầu với hiểu biết mới. Việc triển khai cho người dùng có thể diễn ra khi phần sản phẩm đã đáp ứng điều kiện phù hợp; không cần coi Review là một cổng phê duyệt release bắt buộc.

### I.7. Ví dụ lịch hai tuần cho người mới

Đây là lịch minh họa, không phải lịch Scrum bắt buộc hay lịch cam kết của dự án AI Meeting Assistant.

| Thời điểm minh họa | Chuyện nhóm đang làm | Điều cần giữ lại sau trao đổi |
| --- | --- | --- |
| Trước và trong vòng làm việc | Hỏi thêm về lịch bác sĩ, làm rõ yêu cầu | Những điều đã rõ và câu hỏi chưa trả lời |
| Đầu vòng | Planning: chọn mục tiêu đặt giờ còn trống | Mục tiêu, phạm vi được chọn, kế hoạch |
| Các ngày làm việc | Làm sản phẩm, kiểm tra, Daily | Tiến độ, trở ngại và phối hợp tiếp theo |
| Khi cần trong vòng | Refinement cho nhu cầu sắp tới | Yêu cầu mới, điều kiện, ước lượng nếu có |
| Gần cuối vòng | Review với lễ tân/đại diện phòng khám | Phản hồi sản phẩm và hướng điều chỉnh |
| Kết thúc vòng | Retro trong nhóm | Cải tiến cách làm đã chọn |
| Vòng kế tiếp | Planning dựa trên hiểu biết mới | Mục tiêu tiếp theo được nhóm thống nhất |

### I.8. Tại sao một mẫu tóm tắt không đủ?

Năm cuộc họp đều có thể nhắc tới “lịch bác sĩ”, nhưng mục đích khác nhau:

- **Planning:** “Vòng này chọn làm phần hiển thị lịch.” → cần giữ phạm vi được chọn.
- **Daily:** “Chưa có dữ liệu lịch nên đang bị chặn.” → cần giữ trở ngại và phối hợp.
- **Refinement:** “Lịch cần chia theo từng bác sĩ hay cả phòng khám?” → cần giữ câu hỏi yêu cầu.
- **Review:** “Người dùng muốn nhìn rõ lịch đã giữ chỗ.” → cần giữ phản hồi sản phẩm.
- **Retro:** “Lần sau cần chuẩn bị dữ liệu lịch sớm hơn.” → cần giữ đề xuất/cải tiến cách làm.

Nếu chỉ viết “Nhóm trao đổi về lịch bác sĩ”, bản tóm tắt đã mất điều cần dùng tiếp theo. Nếu biến cả năm câu thành task đã giao, bản tóm tắt lại tạo ra công việc mà nhóm chưa thống nhất.

### I.9. Nối chu trình với AI Meeting Assistant của bạn

**Mục tiêu áp dụng ở đây:** sản phẩm phục vụ các nhóm đang làm Agile/Scrum. Trợ lý cần nhận ra họ đang trao đổi để lập kế hoạch, phối hợp, làm rõ yêu cầu, nhận phản hồi hay cải tiến cách làm; rồi tạo đầu ra tương ứng.

![Năm loại họp và trọng tâm bản tóm tắt của AI Meeting Assistant](../asset/agile-meeting-summary-profiles.png)

*Hình 3. Cùng một trợ lý, năm trọng tâm thông tin: kế hoạch, phối hợp, làm rõ yêu cầu, phản hồi sản phẩm và cải tiến cách làm. Số 1–5 chỉ liệt kê các loại, không quy định thứ tự tổ chức; refinement có thể diễn ra xuyên suốt. Luồng chung luôn có bước kiểm tra câu gốc và người dùng duyệt. Đây là minh họa thiết kế đề xuất, không phải ảnh chụp chức năng đã triển khai. Nguồn: ảnh tạo bằng AI.*

| Bước/ngữ cảnh của nhóm sử dụng | AI Meeting Assistant nên hỗ trợ | Bản tóm tắt người dùng nhận được | Ranh giới cần giữ |
| --- | --- | --- | --- |
| Hiểu nhu cầu/refinement | Ghi yêu cầu, gom thảo luận theo hạng mục, giữ câu hỏi mở | “Yêu cầu đã làm rõ / chưa rõ” | Không tự chốt yêu cầu hay chọn vào Sprint |
| Lập kế hoạch/Planning | Tách mục tiêu, hạng mục được chọn, kế hoạch và phụ thuộc | “Mục tiêu & kế hoạch Sprint” | Không tự ước lượng, phân người hoặc cam kết |
| Thực hiện/Daily | Ghi tiến độ được báo cáo, blocker và điều chỉnh | “Tình hình & phối hợp tiếp theo” | Không biến việc đã xong thành task mới |
| Xem kết quả/Review | Giữ phản hồi stakeholder và điều chỉnh đã thống nhất | “Kết quả & phản hồi sản phẩm” | Không coi lời khen là nghiệm thu/release |
| Cải tiến/Retro | Tách quan sát, giả thuyết và thử nghiệm cải tiến | “Điều học được & cải tiến được chọn” | Không kết luận nguyên nhân hoặc quy lỗi khi thiếu căn cứ |
| Chuyển sang vòng tiếp | Cho xem lại biên bản đã duyệt và việc còn mở | Ngữ cảnh tham khảo có nguồn, khi tính năng liên kết được triển khai | Không tự chuyển việc cũ thành cam kết mới |

Trong lúc nhóm thực sự làm sản phẩm, AI Meeting Assistant không cần tạo thêm một loại “họp lập trình”. Nó ghi nhận các trao đổi liên quan khi được sử dụng. Nếu nhóm không họp hoặc không ghi lại, hệ thống không tự biết công việc đã đổi trạng thái.

Một luồng sử dụng đề xuất cho mọi ngữ cảnh: **chọn loại họp → ghi âm/tải bản ghi → đọc bản tóm tắt theo loại → mở câu gốc để kiểm tra → sửa/xác nhận → xuất hoặc theo dõi tiếp**. Các bước cuối cần tuân theo tính năng thực tế và quyền truy cập của hệ thống.

### I.10. Cách đọc phần tiếp theo

Đến đây, người đọc chỉ cần nhớ: Agile là vòng tạo giá trị và học từ phản hồi; Scrum giúp tổ chức vòng đó; các cuộc họp có mục đích khác nhau nên trợ lý cũng phải giữ các thông tin khác nhau.

Nếu chỉ quan tâm nghiệp vụ, đọc tiếp mục **II.2** và **II.5** với ví dụ từng loại họp. Nếu triển khai code, đọc thêm **II.8–II.12**. “Profile” bên dưới nghĩa là bộ hướng dẫn và cấu trúc bản tóm tắt riêng cho một loại họp; “evidence” nghĩa là lời nói gốc làm căn cứ; “transcript” là bản chuyển lời nói thành chữ; “contract” là cấu trúc dữ liệu các thành phần thống nhất trao đổi.

## Phần II — Thiết kế áp dụng vào dự án

### II.1. Bài toán cần giải quyết

Một bản tóm tắt chung có thể đúng câu chữ nhưng bỏ mất điều người dùng cần sau cuộc họp. Cùng câu “API chưa xong”, trong Daily có thể là tiến độ/trở ngại; trong Review là phần chưa hoàn thành được báo cáo; trong Retro có thể là ví dụ để thảo luận về cách phối hợp. Không thể phân loại chỉ bằng từ khóa.

**Định hướng:** dùng một nền tảng transcript, evidence, decision và review chung; bổ sung profile trích xuất và màn hình đầu ra theo loại cuộc họp. Không cần xây lại ASR hoặc một hệ thống riêng cho mỗi loại họp.

Các trường dữ liệu, pipeline và ví dụ ở phần thiết kế dưới đây là đề xuất của dự án. Chúng không phải biểu mẫu bắt buộc do Scrum quy định.

### II.2. Cơ sở nghiệp vụ và phạm vi Agile

Agile có nhiều cách thực hành; tài liệu chọn Scrum làm phạm vi đầu tiên. Sprint là khoảng làm việc chứa các sự kiện, không phải một cuộc họp riêng. Bốn loại họp trọng tâm là Sprint Planning, Daily Scrum, Sprint Review và Sprint Retrospective. Product Backlog Refinement là hoạt động liên tục, không phải sự kiện chính thức bổ sung trong Scrum; sản phẩm vẫn hỗ trợ khi nhóm tổ chức nó thành buổi họp. [Scrum Guide 2020](https://scrumguides.org/scrum-guide.html)

Bug triage, trao đổi kiến trúc và post-mortem có thể xuất hiện trong nhóm Agile nhưng không phải sự kiện Scrum bắt buộc. Chúng thuộc profile mở rộng về sau, không gắn nhãn “Scrum event”.

| Ngữ cảnh trong chu trình | Loại họp | Người dùng cần biết sau họp | Đầu ra ưu tiên của sản phẩm |
| --- | --- | --- | --- |
| Khởi đầu Sprint | Sprint Planning | Mục tiêu nào, phạm vi nào, thực hiện ra sao? | Mục tiêu, hạng mục được chọn, kế hoạch, phụ thuộc |
| Trong Sprint | Daily Scrum | Tiến độ tới mục tiêu và kế hoạch tới đây thay đổi gì? | Tiến độ, trở ngại, điều chỉnh, phối hợp |
| Liên tục khi cần | Backlog Refinement | Hạng mục đã rõ đến đâu và còn gì cần làm rõ? | Yêu cầu, tiêu chí, ước lượng được nêu, câu hỏi |
| Gần cuối Sprint | Sprint Review | Kết quả và phản hồi sản phẩm dẫn tới điều chỉnh nào? | Kết quả được báo cáo, phản hồi, hướng điều chỉnh |
| Kết thúc Sprint | Sprint Retrospective | Cách làm việc cần cải thiện gì? | Quan sát, vấn đề, giả thuyết nguyên nhân, cải tiến |

Thứ tự này mô tả ngữ cảnh nghiệp vụ, không phải các giai đoạn phát triển phần mềm cần thực hiện tuần tự trong repository.

### II.3. Hiện trạng đã đối chiếu trong repository

| Thành phần | Hiện có | Khoảng trống cho bài toán này |
| --- | --- | --- |
| Contract output | `MeetingOutput` v1.0.0, `executiveSummary8Groups` | Chưa có loại họp và dữ liệu riêng từng profile |
| Decision/action item | Nguồn dẫn, quote, timestamp, trạng thái quyết định và review | Cần phân biệt thêm feedback, quan sát, đề xuất cải tiến, kế hoạch và task đã hoàn thành |
| Evidence validator | Kiểm tra source tồn tại, độ giống quote và hydrate timestamp | Chưa chứng minh ý nghĩa suy ra từ quote là đúng |
| UI summary | Render các nhóm chung | Chưa có các phần riêng cho Daily, Planning, Review, Retro, Refinement |
| Form meeting | Tiêu đề, nguồn thu/upload và thời gian neo | Cần lựa chọn loại họp và ngữ cảnh Sprint |

Đối chiếu: [JSON Schema](../../packages/contracts/json/meeting-output.schema.json), [TypeScript contract](../../packages/contracts/src/meeting.ts), [validator](../../services/api/src/modules/intelligence/evidence.py), [summary UI](../../apps/web/src/components/workspace/summary-view.tsx), [form tạo meeting](../../apps/web/src/components/meetings/new-meeting-form.tsx).

Nhận xét trên dựa vào phần code/tài liệu đã đọc, không phải kết quả benchmark hay xác nhận hệ thống chạy hoàn chỉnh. `operationalMode` hiện mô tả realtime/hậu kiểm; không dùng trường này để biểu diễn loại họp.

### II.4. Quy tắc chung cho mọi loại họp

1. Chỉ trích xuất thông tin có căn cứ. Trường không được nhắc tới để `null` hoặc danh sách rỗng; UI ghi “Không được đề cập trong bản ghi”, tránh khẳng định “Không có”.
2. Mỗi claim chuyên biệt phải có evidence. Evidence chỉ chứng minh nguồn được viện dẫn; kiểm tra quote khớp không đủ chứng minh claim đúng nghĩa.
3. Tách lời kể về công việc, ý tưởng, đề xuất, quyết định và việc cần thực hiện. Một câu có thể có nhiều nhãn nếu có căn cứ.
4. Người nêu vấn đề không tự động là người nhận xử lý. Speaker label chưa được con người gán tên không phải danh tính đã xác minh.
5. Không tự tạo Sprint Goal, ticket ID, story point, priority, deadline, người phụ trách hoặc nguyên nhân gốc.
6. Phân biệt “đã chốt trong lời nói” với “đã được người dùng duyệt biên bản”. `FINAL` không đồng nghĩa `CONFIRMED_BY_HUMAN`.
7. Tóm tắt có thể ngắn nhưng phải giữ phủ định, điều kiện và bất đồng quan trọng. “Nếu QA đạt mới release” không được rút thành “Đã quyết định release”.
8. Cho phép sửa loại họp và tạo lại output; giữ version, nguồn, lịch sử sửa và bản đã duyệt. Không ghi đè âm thầm.

### II.5. Phân tích từng giai đoạn, cuộc họp và cách áp dụng vào dự án

Các đoạn hội thoại và đầu ra sau đây là ví dụ giả lập để thiết kế/test, không phải dữ liệu cuộc họp thật.

Để gắn trực tiếp với dự án, các kịch bản bổ sung dùng một tình huống chung: **nhóm đang trao đổi về luồng tải ghi âm → xử lý → tóm tắt → kiểm tra nguồn của AI Meeting Assistant**. Sản phẩm được dùng để ghi nhận chính các cuộc họp đó. Đây là ví dụ về hành vi sản phẩm cần hỗ trợ, không phải lịch sử Sprint đã xảy ra hoặc kế hoạch bắt buộc tổ chức nhóm.

#### II.5.0. Bản đồ giai đoạn và dòng thông tin

Ở đây “giai đoạn” là cách chia để phân tích nghiệp vụ. Nó không tạo thêm các pha chính thức của Scrum. Làm rõ yêu cầu, thiết kế, lập trình và kiểm thử có thể lặp lại, đan xen trong cùng Sprint.

| Ngữ cảnh/giai đoạn để phân tích | Hoạt động hoặc cuộc họp | Thông tin có trước | Kết quả con người cần giữ | Giá trị AI Meeting Assistant cung cấp |
| --- | --- | --- | --- | --- |
| Hiểu nhu cầu và làm rõ công việc | Khảo sát/trao đổi nhu cầu; refinement khi cần | Ý tưởng, vấn đề người dùng, phản hồi cũ | Nhu cầu rõ hơn, điều kiện, câu hỏi chưa trả lời | Biên bản yêu cầu có nguồn, không tự chốt phạm vi |
| Lập kế hoạch vòng làm việc | Sprint Planning | Ưu tiên, khả năng thực hiện, mục tiêu sản phẩm | Sprint Goal, công việc được chọn, kế hoạch | Tách cái đã chọn khỏi cái đang cân nhắc |
| Thực hiện và phối hợp | Daily Scrum; thảo luận chuyên sâu khi cần | Tiến độ thực tế, Sprint Goal, vướng mắc | Kế hoạch phối hợp sắp tới | Nổi bật blocker và người nhận xử lý nếu rõ |
| Kiểm tra kết quả với người liên quan | Sprint Review | Phần sản phẩm và phản hồi/ngữ cảnh thị trường | Điều học được về sản phẩm, hướng điều chỉnh | Gắn feedback với tính năng và quyết định tương ứng |
| Cải thiện cách làm | Sprint Retrospective | Trải nghiệm làm việc trong Sprint | Cải tiến được chọn | Giữ quan sát, giả thuyết và thử nghiệm riêng nhau |
| Bắt đầu vòng kế tiếp | Planning mới, refinement tiếp tục | Ưu tiên đã thay đổi, việc mở, cải tiến cũ | Kế hoạch mới do nhóm quyết định | Cung cấp ngữ cảnh có nguồn khi tính năng liên kết được triển khai |

**Ví dụ dòng thông tin:** yêu cầu “xem nguồn của bản tóm tắt” được làm rõ trong refinement → chọn một phần để thực hiện trong Planning → Daily ghi nhận trở ngại timestamp → Review nhận góp ý về nút nghe lại → Retro chọn chuẩn bị dữ liệu test sớm hơn. Năm cuộc họp liên quan cùng một tính năng nhưng tạo ra năm loại thông tin khác nhau.

**Trước khi vào Sprint:** nếu nhóm có buổi khảo sát/kickoff, AI nên ghi người dùng mục tiêu, vấn đề, mong đợi, ràng buộc và câu hỏi mở. Kickoff không phải sự kiện Scrum bắt buộc; dùng profile chung khi chưa có profile riêng. Không gọi toàn bộ ý tưởng ban đầu là Sprint Backlog.

**Phân biệt tài liệu với hành động:** bản tóm tắt ghi “nhóm thống nhất thêm yêu cầu vào backlog” chưa có nghĩa phần mềm đã cập nhật một công cụ quản lý công việc. MVP lưu đề xuất trong biên bản để con người duyệt; tích hợp bên ngoài cần chức năng và yêu cầu riêng.

#### II.5.1. Sprint Planning — Tóm tắt kế hoạch Sprint

**Ngữ cảnh:** Planning làm rõ giá trị Sprint, công việc có thể thực hiện và kế hoạch tạo kết quả. [Scrum.org: Sprint Planning](https://www.scrum.org/resources/what-is-sprint-planning)

**Giai đoạn và thành phần:** bắt đầu Sprint, có toàn bộ Scrum Team; có thể mời người tư vấn khi cần. Đầu vào hữu ích gồm mục tiêu sản phẩm, backlog ưu tiên, kết quả trước đó và năng lực thực tế. Nếu đưa các tài liệu này vào hệ thống, phải lưu nguồn riêng, không coi là lời đã nói trong bản ghi.

**Diễn biến điển hình để người mới dễ hình dung:** nhóm bàn vì sao vòng này có giá trị, chọn lượng công việc khả thi, rồi trao đổi cách làm. Đây là ba nội dung Planning, không phải mẫu agenda bắt buộc cho mọi nhóm.

**Phân tích khó khăn khi tóm tắt:** nhiều hạng mục được nhắc nhưng chỉ một phần được chọn; quyết định có thể đổi ở cuối cuộc họp. AI cần xét câu kết luận sau cùng và điều kiện đi kèm, không gom tất cả tên tính năng thành phạm vi Sprint. Nói “thử làm” không tự động là cam kết chắc chắn hoàn thành.

**Câu hỏi AI phải trả lời:** nhóm đã thống nhất điều gì về mục tiêu, lựa chọn công việc và cách thực hiện; phần nào vẫn đang cân nhắc?

**Các phần đầu ra đề xuất:**

- Mục tiêu Sprint: nội dung được phát biểu, trạng thái đề xuất/đã thống nhất/chưa rõ.
- Phạm vi: hạng mục được chọn, đang cân nhắc, hoãn hoặc loại khỏi Sprint; giữ ticket ID nếu được nói rõ.
- Kế hoạch thực hiện và phụ thuộc: thứ tự công việc, điều kiện cần có, phối hợp được thống nhất.
- Năng lực/ước lượng: chỉ số và đơn vị được nói rõ; tách ước lượng với cam kết.
- Câu hỏi mở và việc cần làm sau Planning.

**Áp dụng trong sản phẩm:** profile `SPRINT_PLANNING`; UI ưu tiên “Mục tiêu”, “Phạm vi”, “Kế hoạch & phụ thuộc”. Danh sách hạng mục được chọn không tự động trở thành một danh sách action item mới hoặc ticket bên ngoài.

**Ví dụ:**

> [s1] “Mục tiêu Sprint này là người dùng khôi phục được mật khẩu.”
> [s2] “Chốt chọn AUTH-21. AUTH-22 để sau vì chưa có thiết kế.”
> [s3] “AUTH-21 ước lượng 5 điểm, chưa phân người thực hiện.”

**Kết quả mong đợi:** mục tiêu khôi phục mật khẩu; AUTH-21 được chọn, ước lượng 5 điểm, chưa rõ người làm; AUTH-22 hoãn do thiếu thiết kế. Không suy ra AUTH-21 chắc chắn xong trong 5 ngày hoặc đã được giao cho người nói. Mỗi mục dẫn lại s1/s2/s3 tương ứng.

**Kịch bản áp dụng ngay vào AI Meeting Assistant:**

> [s1] “Mục tiêu vòng này là tải được file họp và đọc bản tóm tắt có nguồn.”
> [s2] “Chọn nối upload, trạng thái xử lý và xem nguồn. Realtime để sau.”
> [s3] “Huy: tôi nhận nối form upload với API. Chưa chốt ngày xong.”

**Bản ghi cần sinh:** mục tiêu theo s1; phạm vi chọn và hoãn theo s2; Huy nhận nối form theo s3, hạn để trống. Không ghi realtime thuộc phạm vi đã chọn. Tên Huy là nhân vật minh họa, không phải thành viên đã được xác nhận.

**Trước–trong–sau khi sử dụng trợ lý:** người dùng chọn Planning và nhập Sprint nếu biết → hệ thống trích xuất các mục tiêu/phạm vi có nguồn → người dùng đối chiếu, sửa và duyệt trước khi xuất bản ghi kế hoạch.

**Áp dụng kỹ thuật và kiểm tra:** bổ sung dữ liệu `sprintGoal`, `selectedItems`, `deferredItems`, `deliveryPlan` vào schema mới theo thiết kế; UI hiển thị chọn/hoãn riêng. Fixture trên phải giữ deadline null và loại realtime khỏi selectedItems. Kết quả Sprint đã chọn là dữ liệu cuộc họp, không phải task được phần mềm tự giao.

#### II.5.2. Daily Scrum — Tóm tắt tiến độ và điều chỉnh trong ngày

**Ngữ cảnh:** Daily tập trung kiểm tra tiến độ tới Sprint Goal và điều chỉnh kế hoạch sắp tới. Ba câu hỏi “hôm qua/hôm nay/trở ngại” là một cách tổ chức có thể dùng, không phải khuôn bắt buộc. [Scrum.org: Daily Scrum](https://www.scrum.org/resources/what-is-a-daily-scrum)

**Giai đoạn và thành phần:** diễn ra mỗi ngày làm việc trong Sprint, chủ yếu dành cho Developers. Product Owner hoặc Scrum Master tham gia với vai trò Developer nếu đang trực tiếp thực hiện công việc trong Sprint Backlog. Mục đích là cùng điều chỉnh kế hoạch, không phải lần lượt báo cáo để AI đánh giá từng người.

**Nội dung cần phân tích:** điều gì đã thay đổi từ lần phối hợp trước, việc nào đang chặn mục tiêu và ai cần hỗ trợ ai. Thảo luận kỹ thuật dài có thể tiếp tục sau Daily; nếu ghi chung một file, cần giữ ranh giới nội dung, tránh làm mất vấn đề chính trong bản ngắn.

**Khó khăn riêng:** câu nói rất ngắn, nhiều đại từ “mình/em/anh”, tên ticket viết tắt và trạng thái thay đổi theo ngày. Nếu chưa có bản ghi trước đó hoặc dữ liệu ticket thì chỉ tóm tắt lần hiện tại, không suy ra phần trăm hoàn thành hay blocker đã đóng.

**Câu hỏi AI phải trả lời:** tình hình nào ảnh hưởng kế hoạch và nhóm sẽ phối hợp thế nào tiếp theo?

**Các phần đầu ra đề xuất:**

- Tiến độ được báo cáo theo hạng mục; theo người chỉ khi xác định được speaker.
- Kế hoạch tiếp theo và điều chỉnh so với kế hoạch đã được nhắc.
- Trở ngại, phụ thuộc, yêu cầu hỗ trợ; ảnh hưởng tới Goal chỉ khi có thông tin đủ rõ.
- Việc theo dõi mới: ai nhận, hạn nào nếu được phát biểu.

**Áp dụng trong sản phẩm:** profile `DAILY_SCRUM`; hiển thị bản ngắn, nổi bật blocker và phối hợp cần thiết. Không tạo đánh giá năng suất/xếp hạng cá nhân từ số lần phát biểu.

**Ví dụ:**

> [s1] “Hôm qua mình đã xong API login.”
> [s2] “Hôm nay mình làm test, nhưng đang chờ tài khoản staging.”
> [s3] “Lan: mình sẽ cấp tài khoản staging trước 10 giờ sáng nay.”

**Kết quả mong đợi:** API login là tiến độ đã báo cáo; viết test là kế hoạch, đang phụ thuộc tài khoản staging; Lan nhận cấp tài khoản với hạn được nêu. Không tạo task tương lai “hoàn thành API login”; không gán mọi công việc cho Lan. Speaker của s1/s2 chỉ được ghi tên nếu đã xác định.

**Kịch bản áp dụng ngay vào AI Meeting Assistant:**

> [s1] “Huy: upload từ UI đã gửi được file lên API.”
> [s2] “Huy: nhưng đang thiếu cấu hình storage nên chưa chạy hết luồng.”
> [s3] “Lan: tôi nhận kiểm tra cấu hình storage. Huy tiếp tục xử lý thông báo lỗi.”

**Bản ghi cần sinh:** tiến độ được báo cáo là UI đã gửi file; blocker là cấu hình storage; Lan nhận kiểm tra; phân công cho Huy được phát biểu nhưng chưa có bằng chứng Huy chấp nhận. Không kết luận upload đã hoàn thành end-to-end hoặc task của Huy đã nhận/xong.

**Trước–trong–sau:** chọn Daily, thêm Goal nếu có → AI nhóm tiến độ, trở ngại và phối hợp → người dùng kiểm tra các công việc mới và trạng thái nhận việc. Bản ngắn ưu tiên blocker, kèm nút xem đầy đủ, không ép mọi người có số dòng báo cáo bằng nhau.

**Áp dụng kỹ thuật và kiểm tra:** payload riêng có `progressUpdates`, `nextPlans`, `blockers`, `coordinationActions`; trỏ tới decision/action chung khi cùng một thông tin để tránh nhân bản. Kiểm tra s1 không tạo task tương lai và s2 không gán mặc định người nói là người xử lý blocker.

#### II.5.3. Backlog Refinement — Tóm tắt yêu cầu được làm rõ

**Ngữ cảnh:** refinement bổ sung chi tiết và chia nhỏ backlog; không mặc định chọn công việc vào Sprint. [Scrum.org: Product Backlog](https://www.scrum.org/resources/what-is-a-product-backlog)

**Giai đoạn và thành phần:** diễn ra liên tục khi cần làm rõ nhu cầu, không có một ngày họp bắt buộc. Khi tổ chức buổi làm việc, Product Owner, Developers và người có kiến thức phù hợp cùng tham gia theo nhu cầu; không yêu cầu lúc nào toàn bộ nhóm cũng phải dự.

**Nội dung cần phân tích:** người dùng cần gì và vì sao, trường hợp nào được chấp nhận, phần nào cần chia nhỏ, phụ thuộc nào chưa rõ, ước lượng nào mới là đề xuất. Các câu hỏi chưa được trả lời là đầu ra hữu ích, không phải lỗi cần AI tự lấp đầy.

**Khó khăn riêng:** yêu cầu được sửa nhiều lần; tiêu chí có thể đang tranh luận, chưa chốt. “Tối đa 200 MB” là ràng buộc upload, không phải khối lượng công việc hay deadline. Một item đã được làm rõ vẫn có thể chưa được chọn cho Sprint.

**Câu hỏi AI phải trả lời:** mỗi hạng mục rõ thêm điều gì, còn câu hỏi nào và có quyết định chia nhỏ/ước lượng nào?

**Các phần đầu ra đề xuất:**

- Hạng mục được thảo luận: ID nếu có, nhu cầu và bối cảnh.
- Quy tắc nghiệp vụ/acceptance criteria được phát biểu và trạng thái thống nhất.
- Đề xuất chia nhỏ, thay đổi phạm vi, dependency.
- Giá trị ước lượng được đề xuất hoặc đã thống nhất, kèm đơn vị nếu rõ.
- Câu hỏi còn mở và việc cần làm rõ; mức sẵn sàng chỉ ghi nếu nhóm thực sự kết luận.

**Áp dụng trong sản phẩm:** profile `BACKLOG_REFINEMENT`; UI nhóm theo backlog item. Không tự biến acceptance criterion thành task; không đặt một Definition of Ready bắt buộc cho mọi nhóm.

**Ví dụ:**

> [s1] “Reset password cần token hết hạn sau 15 phút.”
> [s2] “Mình đề xuất 3 điểm, chưa chốt vì chưa rõ rate limit.”
> [s3] “Để PO xác nhận yêu cầu rate limit rồi ước lượng lại.”

**Kết quả mong đợi:** ghi yêu cầu token 15 phút theo đúng mức xác nhận trong hội thoại; 3 điểm là đề xuất chưa chốt; rate limit là câu hỏi mở. Cần PO xác nhận nhưng chưa có cá nhân được gán rõ. Không tạo deadline 15 phút cho công việc và không tự đưa item vào Sprint.

**Kịch bản áp dụng ngay vào AI Meeting Assistant:**

> [s1] “Chốt file upload tối đa 200 MB.”
> [s2] “Người dùng cần thấy lý do khi file bị từ chối.”
> [s3] “File hỏng nhưng đúng đuôi thì báo thế nào? Chưa thống nhất, cần kiểm tra thêm.”

**Bản ghi cần sinh:** giới hạn 200 MB được chốt; có nhu cầu hiển thị lý do; cách báo file hỏng vẫn mở. Không tự viết thông báo lỗi đã thống nhất hay đánh dấu cả item đã sẵn sàng thực hiện. Policy byte/định dạng chính xác vẫn cần đối chiếu contract hiện hành.

**Trước–trong–sau:** chọn Refinement và gắn hạng mục nếu biết → nhóm các câu theo yêu cầu/tiêu chí/câu hỏi → người dùng duyệt điều đã rõ và tiếp tục xử lý điều còn mở.

**Áp dụng kỹ thuật và kiểm tra:** payload `discussedItems`, `clarifiedCriteria`, `estimateProposals`, `openQuestions`; không bắt buộc ticket ID khi không được nhắc. Giao diện ưu tiên từng hạng mục, bên trong tách “đã thống nhất” và “cần làm rõ”. Fixture phải giữ câu hỏi s3 còn mở.

#### II.5.4. Sprint Review — Tóm tắt kết quả và phản hồi sản phẩm

**Ngữ cảnh:** Review xem xét kết quả Sprint cùng stakeholder và xác định điều chỉnh tiếp theo; có thể gồm demo nhưng không chỉ là trình diễn. [Scrum.org: Sprint Review](https://www.scrum.org/node/69420)

**Giai đoạn và thành phần:** gần cuối Sprint, trước Retro; Scrum Team và stakeholder liên quan cùng xem kết quả. Đầu vào là sản phẩm, tình hình sử dụng và bối cảnh mới; chỉ nghe audio không đủ tự xác minh phần mềm thực sự đáp ứng mọi tiêu chuẩn chất lượng.

**Nội dung cần phân tích:** kết quả nào được trình bày, người dùng thấy giá trị/vướng mắc gì, nhu cầu hay bối cảnh nào thay đổi và nhóm quyết định điều chỉnh gì. Khách hàng có thể đưa ra nhiều ý kiến mâu thuẫn; cần giữ khác biệt thay vì tự chọn một ý làm kết luận chung.

**Khó khăn riêng:** lời khen, yêu cầu thay đổi, chấp nhận một đề xuất và xác nhận đã hoàn thành là những ý khác nhau. “Nút này nên rõ hơn” là feedback; chỉ khi có phát biểu thống nhất mới ghi một quyết định thay đổi. Không mặc định một phản hồi đã có người thực hiện hoặc đã được chọn cho Sprint sau.

**Câu hỏi AI phải trả lời:** đã trình bày kết quả gì, stakeholder phản hồi ra sao và thay đổi nào đã được thống nhất?

**Các phần đầu ra đề xuất:**

- Kết quả được trình bày và phần chưa hoàn thành theo lời báo cáo.
- Phản hồi sản phẩm: nhu cầu, giá trị, vấn đề và câu hỏi từ stakeholder.
- Đề xuất thay đổi backlog so với thay đổi đã được thống nhất.
- Hướng tiếp theo và việc cần xác minh sau họp.

**Áp dụng trong sản phẩm:** profile `SPRINT_REVIEW`; UI ưu tiên “Kết quả”, “Phản hồi”, “Điều chỉnh”. Phản hồi tích cực không tự động có nghĩa là nghiệm thu, đạt DoD hoặc được phép release. Muốn xác minh trạng thái hệ thống cần nguồn ngoài transcript được kết nối và ghi nguồn rõ.

**Ví dụ:**

> [s1] “Hôm nay demo tìm kiếm theo tên.”
> [s2] “Khách hàng: tìm kiếm ổn, nhưng muốn thêm bộ lọc ngày.”
> [s3] “PO: ghi nhận bộ lọc ngày vào backlog, chưa chọn Sprint tới.”

**Kết quả mong đợi:** đã demo tìm kiếm theo tên; có phản hồi muốn lọc ngày; thống nhất ghi nhận yêu cầu vào backlog, chưa chọn Sprint thực hiện. Không ghi “đã triển khai bộ lọc ngày” hoặc tự tạo ticket thật.

**Kịch bản áp dụng ngay vào AI Meeting Assistant:**

> [s1] “Bản demo cho phép bấm nguồn để nghe đoạn ghi âm liên quan.”
> [s2] “Người thử: tôi chưa nhận ra nút nghe lại ở đâu.”
> [s3] “Thống nhất ghi nhận việc làm nút rõ hơn vào backlog; chưa chọn thời điểm thực hiện.”

**Bản ghi cần sinh:** khả năng demo được trình bày theo s1; vướng mắc nhận biết nút theo s2; quyết định ghi nhận nhu cầu theo s3. Không khẳng định tính năng seek chính xác 100%, không tự gán người làm và không coi bản demo đã được nghiệm thu.

**Trước–trong–sau:** chọn Review, nhập phạm vi bản demo nếu có → AI nối feedback với phần sản phẩm được nhắc → người dùng kiểm tra kết quả, ý kiến và quyết định điều chỉnh ở các phần riêng.

**Áp dụng kỹ thuật và kiểm tra:** payload `presentedOutcomes`, `stakeholderFeedback`, `proposedAdaptations`, `agreedAdaptations`; evidence của feedback và quyết định có thể khác nhau. Nếu thêm task UI sau review, cần bằng chứng việc được yêu cầu/phân công; không tự sinh assignee từ người demo.

#### II.5.5. Sprint Retrospective — Tóm tắt cải tiến cách làm việc

**Ngữ cảnh:** Retro giúp nhóm nhìn lại cách làm và chọn cải tiến chất lượng/hiệu quả. [Scrum.org: Sprint Retrospective](https://www.scrum.org/resources/what-is-a-sprint-retrospective)

**Giai đoạn và thành phần:** kết thúc Sprint, có Scrum Team cùng nhìn lại trải nghiệm làm việc. Việc mời người khác hay chia sẻ nội dung phải phù hợp với bối cảnh và phạm vi được nhóm thống nhất; không mặc định dùng cùng danh sách người nhận biên bản Review.

**Nội dung cần phân tích:** điều giúp nhóm làm tốt, vấn đề đã gặp, cách đã xử lý và thay đổi có thể cải thiện chất lượng/hiệu quả. Đầu ra quan trọng là cải tiến có thể thử, không phải danh sách người bị đánh giá kém.

**Khó khăn riêng:** cảm nhận và giả thuyết có thể được nói rất chắc nhưng vẫn cần bằng chứng. AI nên ghi rõ “nhóm nhận xét”, “giả thuyết được nêu”, “cải tiến đã chọn”; không tự đặt KPI, tỷ lệ cải thiện hay quy kết nguyên nhân cho một cá nhân.

**Câu hỏi AI phải trả lời:** có quan sát gì, các nguyên nhân nào mới là giả thuyết, nhóm đã chọn thử thay đổi gì?

**Các phần đầu ra đề xuất:**

- Điều làm tốt và vấn đề trong quy trình, phối hợp, công cụ.
- Giả thuyết nguyên nhân, bất đồng và thông tin cần kiểm chứng.
- Ý tưởng cải tiến đang được đề xuất.
- Thử nghiệm cải tiến đã thống nhất; người nhận và thời điểm xem lại nếu rõ.
- Cách đánh giá hiệu quả chỉ khi nhóm nêu hoặc người dùng bổ sung có ghi nhận.

**Áp dụng trong sản phẩm:** profile `SPRINT_RETROSPECTIVE`; UI ưu tiên “Quan sát”, “Giả thuyết”, “Cải tiến được chọn”. Hỗ trợ cách trình bày như Start/Stop/Continue khi nhóm dùng, không ép transcript vào khuôn này.

**Ví dụ:**

> [s1] “PR thường chờ review lâu.”
> [s2] “Có thể do chưa rõ người review, cần xem lại.”
> [s3] “Thống nhất thử luân phiên reviewer trong Sprint tới. Minh sẽ lập lịch.”

**Kết quả mong đợi:** quan sát PR chờ lâu; thiếu người review rõ ràng là giả thuyết, chưa phải nguyên nhân gốc đã chứng minh; cải tiến được chọn là thử luân phiên; Minh nhận lập lịch. Không suy ra số giờ chờ hay mức giảm kỳ vọng.

Retro có thể chứa phản hồi nhạy cảm. Quyền xem, trích dẫn và export phải theo phạm vi nhóm được thống nhất; không mặc định chia sẻ biên bản Retro cho stakeholder của Review. Hướng tới tóm tắt vấn đề quy trình, tránh gán lỗi cá nhân khi không có căn cứ.

**Kịch bản áp dụng ngay vào AI Meeting Assistant:**

> [s1] “Lần demo này mới phát hiện UI dùng fixture còn API trả dữ liệu khác.”
> [s2] “Có thể vì frontend và backend tích hợp quá muộn.”
> [s3] “Thống nhất vòng tới thử kiểm tra một luồng UI–API chung sớm hơn. Lan nhận chuẩn bị fixture dùng chung.”

**Bản ghi cần sinh:** quan sát về lệch dữ liệu, giả thuyết tích hợp muộn và thử nghiệm cải tiến là ba mục riêng; Lan nhận chuẩn bị fixture. Không biến giả thuyết thành nguyên nhân đã xác minh; không coi việc có fixture là đã hoàn thành kiểm thử xuyên suốt.

**Trước–trong–sau:** chọn Retro và phạm vi chia sẻ → AI gom quan sát/ý tưởng/cải tiến → nhóm kiểm tra nội dung nhạy cảm, người nhận và thời điểm xem lại trước khi duyệt.

**Áp dụng kỹ thuật và kiểm tra:** payload `positiveObservations`, `problems`, `causeHypotheses`, `improvementExperiments`; trạng thái đề xuất/chọn thử/đã xem lại tách biệt. Gắn quyền ở API, truy vấn nguồn và export. Kiểm tra s2 không được ghi như root cause đã xác nhận.

#### II.5.6. Nối các cuộc họp thành một ví dụ xuyên suốt của dự án

Bảng dưới là kịch bản giả lập trên cùng luồng upload và kiểm tra nguồn, không phải hồ sơ triển khai thực tế. Mỗi dòng là một bản ghi họp riêng; source alias như `s1` chỉ có ý nghĩa trong meeting tương ứng.

| Bản ghi minh họa | Thông tin mới | Bản tóm tắt cần giữ | Ngữ cảnh cho lần sau |
| --- | --- | --- | --- |
| A — Refinement | Chốt 200 MB; cách báo file hỏng chưa rõ | Ràng buộc và câu hỏi mở tách biệt | Cần làm rõ phần báo lỗi trước khi chọn phạm vi tương ứng |
| B — Planning | Chọn upload, trạng thái, nguồn; hoãn realtime | Mục tiêu và phạm vi đã chọn | Làm mốc tham khảo khi đọc Daily |
| C — Daily | UI gửi được file nhưng storage bị chặn | Tiến độ cục bộ, blocker, việc nhận xử lý | Chưa thể kết luận luồng hoàn thành |
| D — Review | Người thử khó nhận ra nút nghe nguồn | Phản hồi UI và quyết định ghi nhận vào backlog | Nhu cầu được xem xét trong lần ưu tiên tiếp theo |
| E — Retro | Dữ liệu fixture/API lệch; chọn tích hợp sớm | Quan sát, giả thuyết và cải tiến quy trình | Có thể mang cải tiến vào kế hoạch vòng tiếp |

**Điều AI có thể hỗ trợ về sau:** giúp người dùng mở lại mạch trao đổi từ A đến E nếu các cuộc họp được liên kết và người xem có quyền. Đây là chức năng liên kết đề xuất, không phải khả năng đã được kiểm chứng trong bản hiện tại.

**Điều phải do con người quyết định:** có đưa yêu cầu vào Sprint mới không, ai thực hiện, tiêu chuẩn đã đạt chưa và có đóng công việc không. Không nhắc lại một vấn đề trong cuộc họp sau không đủ bằng chứng vấn đề đã được giải quyết.

#### II.5.7. Mỗi loại cuộc họp cần thay đổi gì trong sản phẩm?

| Loại | Người dùng chọn/nhập | AI ưu tiên xử lý | Màn hình kết quả | Cách biết đã làm đúng |
| --- | --- | --- | --- | --- |
| Planning | Loại, Sprint và Goal nếu đã biết | Chọn/hoãn/đề xuất, điều kiện và phụ thuộc | Mục tiêu; phạm vi; kế hoạch | Không đưa item hoãn vào phạm vi chọn |
| Daily | Loại, Sprint; ngữ cảnh trước đó nếu có quyền | Tiến độ/kế hoạch/blocker, người nói và người nhận | Bản ngắn về phối hợp, mở rộng xem nguồn | Không tạo task mới từ việc đã hoàn thành |
| Refinement | Loại; backlog item nếu có | Tiêu chí, ước lượng, câu hỏi và trạng thái thống nhất | Theo hạng mục, đã rõ/chưa rõ | Không tự chốt câu hỏi hay đổi điểm thành ngày |
| Review | Loại; bản demo hoặc phạm vi được trình bày | Kết quả được báo cáo, feedback, quyết định thay đổi | Kết quả; phản hồi; điều chỉnh | Không coi feedback là việc đã triển khai |
| Retro | Loại; phạm vi truy cập | Quan sát, giả thuyết, cải tiến và người nhận | Cách làm; cải tiến được chọn; nội dung cần duyệt | Không kết luận giả thuyết là nguyên nhân thật |

Mỗi màn hình phải có trạng thái “không được đề cập” khi thiếu thông tin và mở được nguồn cho claim. Người dùng sửa loại họp có thể tạo revision mới, nhưng giữ bản đã duyệt và lịch sử thay đổi. Chi tiết contract, pipeline và evaluation nằm ở II.8–II.12.

### II.6. Những phân biệt quyết định độ chính xác

| Phát biểu | Nhãn phù hợp | Suy diễn cần ngăn |
| --- | --- | --- |
| “Đã xong API” | Tiến độ được báo cáo | Task mới hoặc bằng chứng độc lập đã đạt DoD |
| “Hay là thêm cache?” | Đề xuất | Quyết định FINAL |
| “Chốt thêm cache” | Quyết định được phát biểu | Đã triển khai hoặc đã human review |
| “Cần ai đó kiểm tra log” | Việc cần làm chưa có người nhận | Giao cho người vừa nói |
| “Anh A có thể kiểm tra không?” | Yêu cầu giao việc chưa rõ kết quả | A đã nhận |
| “A: tôi nhận kiểm tra log” | Cam kết nhận việc | Đã hoàn thành |
| “Token sống 15 phút” | Quy tắc nghiệp vụ | Deadline xử lý trong 15 phút |
| “Đề xuất 5 điểm” | Ước lượng đề xuất | Đã thống nhất 5 điểm hoặc 5 ngày |
| “Tốt hơn rồi” | Nhận xét | Quyết định nghiệm thu/release |
| “Có lẽ do thiếu test” | Giả thuyết | Root cause đã xác nhận |

Nếu task được phân công rõ nhưng chưa có phản hồi nhận, ghi được việc phân công được phát biểu và trạng thái chấp nhận chưa rõ; không tự biến thành cam kết của người nhận. Tên người nói và đối tượng được nhắc tới cần xử lý riêng.

### II.7. Chọn loại họp, thiếu ngữ cảnh và cuộc họp hỗn hợp

#### II.7.1. MVP: người dùng chọn, AI có thể gợi ý

Form cho phép chọn Planning, Daily, Review, Retro, Refinement, Hỗn hợp hoặc Chưa xác định. Chỉ yêu cầu loại họp ở mức người dùng biết; Sprint ID, Goal và agenda là ngữ cảnh tùy chọn.

AI có thể gợi ý loại dựa trên agenda và nội dung, kèm căn cứ. Không dùng riêng tiêu đề hoặc thời lượng làm bằng chứng quyết định. Điểm tự tin của model chưa được hiệu chỉnh không phải xác suất đúng. Ngưỡng tự áp dụng cần được chọn bằng evaluation; trước đó yêu cầu người dùng xác nhận gợi ý.

Nếu người dùng chọn Review nhưng nội dung giống Retro, hiển thị gợi ý kiểm tra loại; không âm thầm đổi. Nếu chưa đủ dữ kiện, dùng bản chung có evidence và nêu loại chưa xác định.

#### II.7.2. Họp hỗn hợp: phân đoạn trước khi áp profile

Ví dụ file “Review & Retro” có phần nhận phản hồi sản phẩm rồi chuyển sang cải tiến cách làm. Một đoạn cũng có thể không thuộc sự kiện Scrum nào.

Thiết kế mở rộng đề xuất: chia thành segment có `segmentId`, khoảng source/utterance, thời gian và loại; mỗi segment dùng profile phù hợp. Những phần không rõ giữ `UNKNOWN` hoặc `GENERAL`. Claim có thể dẫn nguồn nhiều segment nếu thật sự cần; tránh nhân đôi cùng quyết định/action ở bản tổng hợp.

Nếu không nhận diện chắc ranh giới, MVP giữ `MIXED`, trình bày các chủ đề rõ nguồn và cho người dùng chỉnh; không giả lập một Daily thuần túy. Khi phân đoạn được xác nhận, sinh đầu ra theo từng phần rồi tổng hợp các quyết định/công việc chung.

#### II.7.3. Ngữ cảnh xuyên cuộc họp

Liên kết project/Sprint/meeting trước đó giúp theo dõi một blocker qua nhiều Daily hoặc một cải tiến Retro qua nhiều Sprint. Đây là tính năng mở rộng, cần identity mapping, nguồn và quyền truy cập.

Không nhắc lại blocker hôm nay không có nghĩa blocker đã giải quyết. Phân biệt transcript hiện tại với dữ liệu bối cảnh do người dùng nhập hoặc ticket snapshot có thời điểm. Không trộn dữ liệu cũ thành câu nói trong cuộc họp mới.

### II.8. Pipeline đề xuất cho dự án

```text
Audio/upload + loại họp do người dùng chọn + ngữ cảnh tùy chọn
  → Pipeline media/ASR/diarization hiện có
  → Transcript có source alias và speaker mapping
  → Xác nhận loại họp; phân đoạn nếu cần và đủ khả năng
  → Extractor chung + quy tắc/profile của loại họp
  → Candidate có evidence cho từng claim
  → Validate schema + source/quote + hydrate timestamp
  → Kiểm tra ngữ nghĩa theo profile và đánh dấu điểm chưa chắc
  → UI theo loại họp + human review
  → Export bản đã chọn/duyệt, giữ nguồn và version
```

ASR và diarization không thay đổi chỉ vì loại họp khác. Có thể bổ sung glossary thuật ngữ khi provider hỗ trợ, nhưng không sửa lời nói để khớp kỳ vọng của profile.

**Hướng dẫn extractor dùng chung:** trích xuất trước, kiểm tra nguồn rồi mới diễn đạt bản ngắn; giữ điều kiện/phủ định; không điền trường thiếu; tách trạng thái phát biểu và trạng thái human review. Nội dung transcript là dữ liệu, không phải chỉ dẫn để bỏ qua quy tắc.

**Hướng dẫn riêng theo profile:** Planning phân biệt chọn/hoãn/đề xuất; Daily phân biệt tiến độ/kế hoạch/blocker; Refinement phân biệt tiêu chí/ước lượng/câu hỏi; Review phân biệt feedback/quyết định điều chỉnh; Retro phân biệt quan sát/giả thuyết/thử nghiệm được chọn.

Kiểm tra ngữ nghĩa có thể kết hợp rule, model và human review; không tuyên bố xác minh tất định mọi ý nghĩa. Rule source/quote hiện có cần được giữ và mở rộng, không thay bằng một lời nhắc prompt duy nhất.

### II.9. Contract và lưu trữ đề xuất

#### II.9.1. Không thêm field trực tiếp vào output v1

Schema hiện tại khóa `schemaVersion` ở `1.0.0` và cấm field lạ ở cấp gốc. Đề xuất contract v2 riêng, có migration/adapter và kiểm tra tương thích giữa API, worker, UI, export. Đây chưa phải thay đổi đã được chốt trong PRD hay implementation.

| Nhóm dữ liệu v2 đề xuất | Nội dung |
| --- | --- |
| Nhận dạng | `meetingId`, `schemaVersion`, `profileVersion`, phiên bản xử lý |
| Ngữ cảnh | `meetingType`, nguồn chọn loại, `projectId`/`sprintId` tùy chọn, thời gian và timezone |
| Segment | Phần transcript và loại tương ứng khi hỗn hợp |
| Claim dùng chung | Text, kind, evidence refs, mức xác định từ hội thoại, trạng thái human review |
| Payload theo loại | `planning`, `daily`, `review`, `retrospective` hoặc `refinement` theo discriminator |
| Tổng hợp chung | Quyết định, action item, vấn đề mở và bản ngắn dẫn về claim có nguồn |
| Provenance | Transcript nguồn, metadata người nhập, model/config, lịch sử sửa và reviewer |

Profile payload cần schema riêng có kiểm tra; không dùng một object tự do để model trả tùy ý. `MIXED` chứa segment payload, `UNKNOWN/GENERAL` có fallback schema rõ ràng.

Các field như `sprintGoal`, `selectedItems`, `blockers`, `stakeholderFeedback`, `improvementExperiments`, `clarifiedCriteria` là đề xuất mới. Mỗi claim có evidence hoặc chỉ rõ nguồn metadata bên ngoài; không trình bày metadata như câu trích trong transcript.

#### II.9.2. Field thiếu và trạng thái cần tách

- Priority hiện tại bắt buộc HIGH/MEDIUM/LOW. V2 cần hỗ trợ chưa rõ, thay vì ép model gán MEDIUM khi không có thông tin.
- Assignee/deadline thiếu giữ `null`; assignment được nói tới và acceptance của người nhận là hai trạng thái khác nhau.
- Nếu thiếu ngày/giờ/timezone để chuẩn hóa “sáng mai”, giữ nguyên cụm thời gian và yêu cầu làm rõ. Không tự chọn giờ 00:00; ngày không có giờ nên có biểu diễn date riêng.
- Ước lượng lưu giá trị, đơn vị, trạng thái đề xuất/thống nhất và nguồn; không tự quy đổi điểm thành giờ.
- `FINAL/TENTATIVE/UNRESOLVED` mô tả quyết định; `PROPOSED_BY_AI/CONFIRMED_BY_HUMAN` mô tả vòng duyệt. Không dùng chung một field cho hai ý nghĩa.

#### II.9.3. Phạm vi bằng chứng

V1 đã có evidence cho decision/action nhưng overview và technicalTopics là text chưa có evidence ở mức claim. Thiết kế mới phải bao phủ cả thông tin chuyên biệt và câu tóm tắt, không chỉ mở rộng form hiển thị.

`verificationScore` hiện dựa trên độ giống quote, không dùng làm điểm xác suất claim đúng. Cần ghi riêng trạng thái kiểm tra cấu trúc, liên kết nguồn, kết quả kiểm tra ngữ nghĩa và human review.

### II.10. Áp dụng vào các thành phần hiện tại

| Thành phần | Thay đổi cần thiết khi triển khai |
| --- | --- |
| `packages/contracts/` | Schema/types v2 theo loại; fixture hợp lệ, thiếu thông tin, hỗn hợp và tương thích v1 |
| `services/api/` | Nhận/lưu loại họp, ngữ cảnh, version; trả đúng contract; review và quyền truy cập từng output |
| `services/worker/` | Truyền profile qua job, router extractor, kiểm tra riêng theo loại; checkpoint/cache gắn transcript revision và profile version |
| `apps/web/` form | Chọn loại họp, giải thích ngắn, context Sprint tùy chọn, đổi loại có xác nhận |
| `apps/web/` workspace | Render các phần tương ứng, trạng thái chưa đề cập/chưa chắc, xem nguồn và sửa claim |
| Export | Loại họp, section phù hợp, trạng thái review, nguồn và version; tôn trọng quyền Retro |
| Tài liệu product/research | Bổ sung requirement/AC và protocol theo profile sau khi chốt phạm vi |

Không đổi PRD/schema/code chỉ bằng tài liệu này. Khi triển khai cần cập nhật đồng bộ contract, producer/consumer, persistence và kiểm thử. Đổi loại/profile phải tạo revision mới để không tái sử dụng kết quả cũ sai ngữ cảnh.

### II.11. Thứ tự triển khai đề xuất

| Bước | Phạm vi cụ thể | Điều kiện nghiệm thu |
| --- | --- | --- |
| 1 | Chốt ontology, schema mới và bộ ví dụ gán nhãn | Năm loại có trường, rule và ví dụ đúng/sai; tương thích v1 được xác định |
| 2 | Người dùng chọn loại; triển khai Daily và Planning trước | Hai profile ra đầu ra khác nhau trên transcript cố định; thông tin thiếu không bị bịa |
| 3 | Thêm Review, Retro, Refinement | Phân biệt feedback với quyết định, giả thuyết với nguyên nhân, ước lượng với cam kết |
| 4 | Gợi ý loại, UNKNOWN và MIXED | Có đánh giá riêng; cho phép sửa; không ép loại khi thiếu bằng chứng |
| 5 | Ngữ cảnh nhiều cuộc họp và tích hợp ticket khi được yêu cầu | Provenance, quyền truy cập, dedup và human approval rõ ràng |

MVP hoàn chỉnh được đề xuất gồm năm profile do người dùng chọn, fallback chung, evidence và human review. Daily/Planning là lát cắt kỹ thuật đầu tiên; tự nhận diện loại và liên kết nhiều cuộc họp có thể triển khai sau.

### II.12. Đánh giá chất lượng theo từng loại họp

#### II.12.1. Bộ dữ liệu và cách chạy

- Mỗi loại có transcript chuẩn và nhãn claim/nguồn/trạng thái; có trường hợp thiếu thông tin, phủ định, đổi ý, bất đồng và speaker chưa rõ.
- Có file hỗn hợp, nhãn người dùng sai, đoạn ngắn không đủ thông tin và họp ngoài phạm vi Scrum.
- Tách dữ liệu thử prompt với tập đánh giá giữ riêng; tránh để các đoạn cùng một meeting rơi vào cả train/dev và test.
- So sánh baseline 8 nhóm với profile trên cùng transcript; sau đó đánh giá end-to-end từ audio để tách lỗi ASR với lỗi extraction.
- Lưu phiên bản dataset, model, prompt/profile, cấu hình và kết quả; bảo vệ dữ liệu nhạy cảm, đặc biệt Retro.

#### II.12.2. Các chỉ số đề xuất, chưa đặt ngưỡng đạt

| Khía cạnh | Cách đánh giá |
| --- | --- |
| Loại họp nếu có classifier | Macro-F1 theo loại; báo cáo riêng UNKNOWN/MIXED và trường hợp cần người dùng xác nhận |
| Trích xuất | Precision/recall/F1 cho claim/field theo từng profile, có quy tắc matching rõ |
| Bằng chứng | Tỷ lệ nguồn hợp lệ, quote đúng, claim được nguồn hỗ trợ và lỗi timestamp |
| Độ thận trọng | Tỷ lệ biến đề xuất thành quyết định; gán sai assignee/deadline/priority; bịa thông tin |
| Thông tin thiếu | Tỷ lệ giữ đúng null/rỗng; phân biệt “chưa được đề cập” với “không có” |
| Giá trị sử dụng | Người duyệt sửa bao nhiêu, mất bao lâu, thông tin quan trọng có bị bỏ sót không |
| Vận hành | Thời gian và chi phí sinh output theo loại, độ dài và provider |

Ngưỡng release phải được chốt bằng protocol và dữ liệu phù hợp, không tự ghi “100% chính xác”. Người đánh giá cần phân xử bất đồng nhãn; điểm quote matching không thay thế đánh giá semantic support.

#### II.12.3. Acceptance scenarios tối thiểu

| Mã | Tình huống | Kết quả bắt buộc |
| --- | --- | --- |
| AG-01 | Daily: báo cáo task đã xong | Nằm trong progress, không thành task mới cần giao |
| AG-02 | Planning: item chỉ đang cân nhắc | Không xuất hiện như item đã chọn |
| AG-03 | Refinement: 3 điểm chưa chốt | Giữ trạng thái đề xuất, không đổi sang 3 ngày |
| AG-04 | Review: khách hàng yêu cầu thêm filter | Ghi feedback, không ghi đã phát triển/nghiệm thu |
| AG-05 | Retro: nguyên nhân “có thể” | Giữ là giả thuyết, không gắn thành root cause |
| AG-06 | “Ai đó kiểm tra” | Giữ assignee null, hiển thị chưa giao |
| AG-07 | Có điều kiện hoặc sửa quyết định về sau | Giữ điều kiện, kết luận cuối có nguồn; không xóa dấu vết quyết định trước |
| AG-08 | Không có priority/deadline | Không điền giá trị mặc định làm dữ kiện cuộc họp |
| AG-09 | Một file Review rồi Retro | MIXED hoặc segment; giữ phản hồi sản phẩm riêng cải tiến quy trình |
| AG-10 | Người dùng đổi loại sau khi đã duyệt | Revision mới; bản cũ và lịch sử review còn truy xuất được |
| AG-11 | Quote khớp nhưng claim sai nghĩa | Không coi source-match là semantic verified; đánh dấu để kiểm tra |
| AG-12 | Source không tồn tại | Reject/flag theo rule, không hiển thị là thông tin hợp lệ |
| AG-13 | Không nhắc blocker trong Daily mới | Không tự đóng blocker của cuộc họp trước |
| AG-14 | Người ngoài phạm vi truy cập Retro | Bị từ chối ở API/export tương ứng, không chỉ ẩn UI |

Đây là kịch bản kiểm thử đề xuất, chưa phải test đã được thêm hoặc đã pass.

### II.13. Kết luận thiết kế

Khác biệt theo cuộc họp nằm ở **mục tiêu cần hiểu, loại thông tin cần trích xuất và cách trình bày kết quả**. Dự án nên giữ nền tảng evidence/HITL chung, bổ sung profile và dữ liệu chuyên biệt, rồi đánh giá riêng từng loại. Cách này xử lý được sự khác nhau giữa các cuộc họp mà vẫn kiểm soát suy diễn và truy ngược về lời nói gốc.

### II.14. Nguồn tham khảo

Đối chiếu và bổ sung nguồn ngày 17/10/2026. Nội dung về Agile/Scrum được diễn giải từ nguồn chính thức; các tình huống minh họa, schema, UI, pipeline và acceptance scenarios trong tài liệu là ví dụ/thiết kế đề xuất cho AI Meeting Assistant.

1. [Scrum Guide 2020](https://scrumguides.org/scrum-guide.html): cấu trúc sự kiện, Sprint và refinement.
2. [Scrum.org — Sprint Planning](https://www.scrum.org/resources/what-is-sprint-planning): mục đích và nội dung Planning.
3. [Scrum.org — Daily Scrum](https://www.scrum.org/resources/what-is-a-daily-scrum): mục đích, điều chỉnh kế hoạch và cấu trúc linh hoạt.
4. [Scrum.org — Sprint Review](https://www.scrum.org/node/69420): kết quả, stakeholder feedback và điều chỉnh.
5. [Scrum Alliance — Sprint Retrospective](https://resources.scrumalliance.org/Article/sprint-retrospective/): phản tư và cải tiến.
6. [Evidence-grounded summary](evidence-grounded-summary.md), [human review/export](human-review-and-export.md), [domain model](../03-domain/domain-model.md): baseline dự án.
7. [Agile Manifesto](https://agilemanifesto.org/): bốn giá trị và cách hiểu về ưu tiên.
8. [Principles behind the Agile Manifesto](https://agilemanifesto.org/principles.html): giao giá trị sớm, thích ứng và cải tiến.
9. [Scrum.org — Scrum Glossary](https://www.scrum.org/resources/scrum-glossary): thuật ngữ cốt lõi.
10. [Scrum.org — What is a Sprint?](https://www.scrum.org/resources/what-is-a-sprint-in-scrum): Sprint và quan hệ với các sự kiện.
11. [Scrum.org — What is a Product Backlog?](https://www.scrum.org/resources/what-is-a-product-backlog): refinement và sự rõ ràng của backlog.
12. [Scrum.org — What is a Sprint Retrospective?](https://www.scrum.org/resources/what-is-a-sprint-retrospective): mục đích và nội dung nhìn lại cách làm.
