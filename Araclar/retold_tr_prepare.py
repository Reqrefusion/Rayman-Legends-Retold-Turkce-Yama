"""Polish the Turkish translation and fit it to the retail text record sizes."""
from pathlib import Path
from collections import Counter
import argparse
import re
from ceviri_kontrol import parse_translation, translation_json
import retold_sdf as sdf

# Numbered slots denote complete, opaque game control icons and markup tokens.
PROMPTS={
    "Press {0} to make {1} cut the rope":"{0}: {1} ipi kessin",
    "Press {0} to make {1} press the button":"{0}: {1} düğmeye bassın",
    "Press {0} to make {1} grab the wheel.":"{0}: {1} çarkı tutsun.",
    "Press {0} to make {1} grab the wheel (a real wheel not a steering wheel)":"{0}: {1} çarkı tutsun",
    "Press {0} repeatedly to make {1} tickle the enemy":"{0} tuşuna art arda bas: {1} düşmanı gıdıklasın",
    "Press {0} to make {1} tickle the enemy":"{0}: {1} düşmanı gıdıklasın",
    "Press {0} to make {1} poke the creature in the eye":"{0}: {1} yaratığın gözünü dürtsün",
    "Press {0} to make {1} poke the eye of the creature":"{0}: {1} yaratığın gözünü dürtsün",
    "Press {0} to make {1} poke the ghosts in the eyes":"{0}: {1} hayaletlerin gözlerini dürtsün",
    "Press {0} to make {1} poke the eyes of the ghosts":"{0}: {1} hayaletlerin gözlerini dürtsün",
    "Press {0} to make {1} poke the plant in the eye":"{0}: {1} bitkinin gözünü dürtsün",
    "Press {0} to make {1} poke the eye of the plant":"{0}: {1} bitkinin gözünü dürtsün",
    "Press {0} to make {1} activate the lever":"{0}: {1} kolu çeksin",
    "Press {0} to make {1} move/action the lever":"{0}: {1} kolu çeksin",
    "Hold {0} or {1} to make {2} rotate the wheel":"{0} veya {1} tuşunu basılı tut: {2} çarkı çevirsin",
    "Hold {0} or {1} to make {2} rotate the wheel.":"{0} veya {1} tuşunu basılı tut: {2} çarkı çevirsin.",
    "Use {0} to make {1} rotate the wheel.":"{0}: {1} çarkı çevirsin.",
    "Rotate the Joy-Con to make {0} turn the wheel.":"Joy-Con'u döndür, {0} çarkı çevirsin.",
    "Press {0} to give orders to {1}":"{0}: {1} için komut ver",
    "Use {0} to dive":"{0}: Dal",
    "Press {0} to wake up the heroes.":"Kahramanları uyandırmak için {0} tuşuna bas.",
    "Press {0} to wake up the heroes":"Kahramanları uyandırmak için {0} tuşuna bas",
    "Tap the touch screen to wake the heroes up {0}":"Kahramanları uyandırmak için ekrana dokun {0}",
    "Press {0} if you want to stop playing with Murfy.":"Murfy ile oynamayı bırakmak için {0} tuşuna bas.",
    "Use {0} to make your choice":"{0}: Seç",
    "Hold {0} + {1} up slopes to perform wallrun":"{0} + {1}: Duvarda koş (basılı tut)",
    "{0} to shoot":"{0}: Ateş et",
    "{0} to enter":"{0}: Gir",
    "{0} to exit":"{0}: Çık",
    "Run with {0} + {1}":"{0} + {1}: Koş",
    "Hold {0} to sprint":"{0} basılı: Koş",
    "Press {0} to hit":"{0}: Vur",
    "Press {0} to jump":"{0}: Zıpla",
    "Press {0} to enter the frame":"{0}: Tabloya gir",
    "Hold {0} to inhale,\nthen press {1} to shoot":"{0}: İçine çek (basılı tut)\n{1}: Fırlat",
    "Press {0} to Punch":"{0}: Yumruk at",
    "{0} + {1} to Crush Attack":"{0} + {1}: Ez",
    "Press {0} to jump from wall to wall":"{0}: Duvardan duvara zıpla",
    "Hold {0} to inhale":"{0} basılı: Çek",
    "{0} to shoot what you inhaled":"{0}: Fırlat",
    "Hold {0} to charge, then release":"{0}: Basılı tut, sonra bırak",
    "Press {0} to make {1} move the bouncing plant":"{0}: {1} zıplayan bitkiyi oynatsın",
    "Press {0} to make {1} move the flying shield forward":"{0}: {1} uçan kalkanı ileri itsin",
    "Press {0} to make {1} move the flying shield backwards":"{0}: {1} uçan kalkanı geri çeksin",
    "Press {0} to make {1} move the evil saw":"{0}: {1} testereyi oynatsın",
    "{0} + {1} to swim faster":"{0} + {1}: Hızlı yüz",
    "Press {0} to make {1} move the flying shield":"{0}: {1} kalkanı oynatsın",
    "Press {0} to make {1} move the platform":"{0}: {1} platformu oynatsın",
    "Press {0} to make {1} move the metal object":"{0}: {1} metali oynatsın",
    "Press {0} to make {1} spread guacamole":"{0}: {1} guacamole sürsün",
    "Press {0} + {1} to swim faster":"{0} + {1}: Hızlı yüz",
    "Hold {0} or {1} to make {2} turn the wheel.":"{0} veya {1} tuşunu basılı tut: {2} çarkı çevirsin.",
    "Press {0} to make {1} cut the stilts":"{0}: {1} sırıkları kessin",
    "Hold {0} to make {1} eat some cake":"{0} tuşunu basılı tut: {1} pasta yesin.",
    "Use {0} to change size":"{0}: Boyut değiştir",
    "Hold {0} to charge, then release for a super punch":"{0}: Güç topla, yumruk için bırak",
    "Use any funnel shape or {0} to change size":"Huni veya {0} ile boyut değiştir",
    "Press {0} to make {1} lift the obstacle":"{0}: {1} engeli kaldırsın",
    "{0} + {1} on {2} to pull turnips out of the ground":"{0} + {1} ile {2} üzerindeki şalgamı sök",
    "Press {0} to make {1} move the obstacle":"{0}: {1} engeli oynatsın",
    "{0} to fire punches":"{0}: Yumruk fırlat",
    "Press {0} to move":"{0}: Hareket et",
    "Hold {0} to glide":"{0}: Süzül (basılı tut)",
    "Press {0} to slide":"{0}: Kay",
    "Press {0} repeatedly to swim faster":"{0}: Hızlı yüzmek için art arda bas",
    "Press {0} to punch":"{0}: Yumruk at",
    "Press {0} to jump, then press {1} to glide":"{0}: Zıpla, {1}: Süzül",
}
PREFERRED={
    'You finished my [HIGHLIGHT]Extreme Challenges[/HIGHLIGHT]? Yer not as soft as I thought.':'[HIGHLIGHT]Zorlu Mücadelelerimi[/HIGHLIGHT] bitirdin, öyle mi? Sandığım kadar narin değilmişsin.',
    'You did it! You saved all the Teensies in {0}!':"Başardın! {0} bölümündeki bütün Teensy'leri kurtardın!",
    'Congratulations! You reached Level {0} in the Cave of Trials and unlocked a new set of player portraits':"Tebrikler! Sınavlar Mağarası'nda {0}. seviyeye ulaştın ve yeni oyuncu portreleri açtın.",
    'You completed an Old Deep Nightmare Challenge without dying':'Bir Eski Derin Kâbus sınavını ölmeden bitirdin.',
    'You unlocked a total of 30 Portraits and Backgrounds for your Player Card!':'Oyuncu kartın için toplam 30 portre ve arka plan açtın!',
    'As king, I am called to judge many dance competitions. The pressure is enormous.':'Kral olarak beni sık sık dans yarışmalarına jüri yapıyorlar. Baskısı büyük.',
    'Cloud Save and Cross Progression':'Bulut Kaydı ve Platformlar Arası İlerleme',
    'Do not allow the use of automatic Cloud Save to support Cross Platform':'Platformlar arası ilerleme için otomatik bulut kaydını kapat.',
    'DAILY CHALLENGE LEADERBOARD':'GÜNLÜK MÜCADELE SIRALAMASI',
    'WEEKLY CHALLENGE LEADERBOARD':'HAFTALIK MÜCADELE SIRALAMASI',
    'You completed a Demon Showdown Challenge withouth dying':"Bir İblis Düellosu'nu ölmeden bitirdin.",
    'Press once to ask Murphy to tickle, press again to stop':"Murphy'nin gıdıklaması için bir kez, durması için tekrar bas.",
    'The last Teensie is already gone! Try going faster to save the 3 Teensies!':'Son Teensy çoktan gitti! Üçünü de kurtarmak için daha hızlı ol.',
    'Beat the 4 challengers which have been proposed to you during any challenge':'Bir mücadelede karşına çıkan 4 rakibi yen.',
    'You beat the 4 challengers which have been proposed to you during any challenge':'Bir mücadelede karşına çıkan 4 rakibi yendin.',
    'You unlocked a total of at least 30 Portraits and/or Backgrounds for your player Card':'Oyuncu kartın için toplamda en az 30 portre ya da arka plan açtın.',
    'Get a Diamond or a Gold Hat during a Weekly Challenge (Extreme or Normal) three weeks in a row':"Normal veya zorlu Haftalık Mücadele'de üst üste üç hafta Elmas ya da Altın Şapka kazan.",
    'You got at least a Silver Hat during a Demon Showdown or an Old Deep Nightmare Challenge with a modifier':"Bir İblis Düellosu'nda veya değiştirici etkinken bir Eski Derin Kâbus sınavında en az Gümüş Şapka kazandın.",
    'The online configuration was updated while your session was in progress. To ensure a consistent experience, your current run has been terminated':'Çevrimiçi ayarlar oturum sırasında güncellendi. Bu yüzden o sırada oynadığın mücadele sona erdi.',
    "No one messes with the [HIGHLIGHT]Glade of Dreams[/HIGHLIGHT] while Rayman's around!":"Rayman buradayken kimse [HIGHLIGHT]Düşler Diyarı[/HIGHLIGHT]'na bulaşamaz!",
    "In my boutique you may [HIGHLIGHT]switch to any hero you please[/HIGHLIGHT], we don't judge.":'Dükkânımda [HIGHLIGHT]istediğin kahramana geçebilirsin[/HIGHLIGHT]. Kimse seni yargılamaz.',
    'I have to give it to the Toads: security in the [HIGHLIGHT]Iron Shell[/HIGHLIGHT] is top notch.':"Kurbağaların hakkını vermek gerek. [HIGHLIGHT]Demir Kabuk[/HIGHLIGHT]'un güvenliği kusursuz.",
    'I had a friend who lived in the [HIGHLIGHT]Stinkbog[/HIGHLIGHT]. Toads kept stealing his mail.':"Bir arkadaşım [HIGHLIGHT]Kokar Bataklık[/HIGHLIGHT]'ta yaşardı. Kurbağalar postasını durmadan çalardı.",
    'I was a fan of the [HIGHLIGHT]Luchador[/HIGHLIGHT]. Now I hope he loses his title to El Monstruo.':"Eskiden [HIGHLIGHT]Luchador[/HIGHLIGHT]'un hayranıydım. Şimdi unvanını El Monstruo'ya kaptırmasını umuyorum.",
    'Should we take off our shoes in [HIGHLIGHT]Mount Elysium[/HIGHLIGHT]? It feels like a sacred place.':"[HIGHLIGHT]Elysium Dağı[/HIGHLIGHT]'nda ayakkabılarımızı çıkaralım mı? Burası kutsal bir yere benziyor.",
    "I'm not big on [HIGHLIGHT]Charms[/HIGHLIGHT], myself, but you kids sure seem to think highly of them.":'Ben [HIGHLIGHT]tılsımlara[/HIGHLIGHT] pek meraklı değilim ama siz gençler onlara çok önem veriyorsunuz.',
    "You'll need confidence to face [HIGHLIGHT]Grunderbite[/HIGHLIGHT]. A new outfit should do the trick.":"[HIGHLIGHT]Grunderbite[/HIGHLIGHT]'la yüzleşmek için kendine güvenmen gerek. Yeni bir kıyafet işe yarar.",
    'Eat nothing in [HIGHLIGHT]Mystic Mesa[/HIGHLIGHT]: their rations are delicious, but make one sluggish.':"[HIGHLIGHT]Gizemli Plato[/HIGHLIGHT]'da hiçbir şey yeme. Yemekleri lezzetli ama insanı ağırlaştırıyor.",
    'I have looked after the [HIGHLIGHT]Glade of Dreams[/HIGHLIGHT] since it began. No two days are alike.':"[HIGHLIGHT]Düşler Diyarı[/HIGHLIGHT]'na kurulduğu günden beri göz kulak olurum. Hiçbir gün bir diğerine benzemez.",
    'You gotta be careful in [HIGHLIGHT]Mystic Mesa[/HIGHLIGHT]: if you dream it, you may end up eating it.':"[HIGHLIGHT]Gizemli Plato[/HIGHLIGHT]'da dikkatli ol. Rüyanda gördüğün şey sofrana gelebilir.",
    'Playing {0} while connected to the Internet requires you to be logged into a Ubisoft Account. This will let you enjoy Ubisoft Connect benefits:':'{0} oyununu internete bağlı oynamak için Ubisoft hesabınla oturum açman gerekir. Böylece Ubisoft Connect avantajlarından yararlanabilirsin:',
    'Uplay Login':'Uplay Oturum Açma',
    'Murray of the Deep':"Derinlerin Murray'i",
    'You were almost there! You must reach at least [m:1] meters. Try again!':'Çok yaklaştın! En az [m:1] metreye ulaşmalısın. Yeniden dene!',
    'You were almost there!\nYou need to collect at least [m:1] Lums.\nTry again!':'Çok yaklaştın!\nEn az [m:1] Lum toplamalısın.\nYeniden dene!',
    'Finish Lucha Libre Get Away to earn 30 points.':"30 puan kazanmak için “Lucha Libre'den Kaçış” tablosunu bitir.",
    'Send friend requests by selecting Challengers on the Wii\xa0U GamePad leaderboard screen.':"Wii U GamePad'deki skor tablosunda rakipleri seçip arkadaşlık isteği gönder.",
    'Unbelievable! \nYou saved this world from the Nightmares!\nEnjoy these 10 lucky tickets!\n... And since rhythm flows in your blood, I shall also give you 30,000 Lums!':'İnanılmaz!\nBu dünyayı kâbuslardan kurtardın!\nBu 10 şans bileti senin!\nRitim kanında var. Bu yüzden sana 30.000 Lum daha veriyorum!',
    'Are you sure you want to restart the Level?':'Bölüm yeniden başlatılsın mı?',
    'Almost there! Scratch more Lucky Tickets to find the last missing Teensies!':"Az kaldı! Son kayıp Teensy'leri bulmak için daha fazla şans bileti kazı!",
    'Closest Challengers [m:1]':'Sana en yakın rakipler [m:1]',
    'Break this lock by scratching a lucky ticket.':'Bu kilidi açmak için bir şans bileti kazı.',
    "You're entering a 8-bit painting. Enjoy the trip back in time where glitches and big pixels were considered cutting edge.":'8 bitlik bir tabloya giriyorsun. Yazılım hatalarının ve kocaman piksellerin son teknoloji sayıldığı günlere dönmenin tadını çıkar!',
    'Your network connection has been lost and your score could not be posted on the challenge leaderboard.  Do you want to sign-in again to register your score?':'Ağ bağlantın kesildi ve puanın mücadele sıralamasına yazılamadı. Puanını kaydetmek için yeniden oturum açılsın mı?',
    'Storage device containing gamer profile in use has been become unavailable. Data could not be saved.':'Kullanımdaki oyuncu profilinin bulunduğu depolama aygıtına erişilemiyor. Veriler kaydedilemedi.',
    'In the misguided belief of his invisibility, Glob Cell deploys stealth in each and every move. Everybody knows perfectly well who he is, however, and pretends not to see him to keep him happy.':'Glob Cell görünmez olduğunu sanıp her adımını gizlice atıyor. Herkes onun kim olduğunu biliyor ama onu mutlu etmek için görmezden geliyor!',
    'Your save data was made with a more recent version of Rayman Legends®. Please, update the game or choose "New Game" to create new save data.':"Kayıt verilerin Rayman Legends®'ın daha yeni bir sürümüyle oluşturulmuş. Oyunu güncelle veya yeni kayıt oluşturmak için “Yeni Oyun”u seç.",
    'You are about to exit the current tournament. All progress will be lost. Are you sure?':'Turnuvadan çıkmak üzeresin. Tüm ilerleme silinecek. Emin misin?',
    'I have heard much of this "[HIGHLIGHT]co-op mode[/HIGHLIGHT]". I would see it for myself, NOW.':'Bu “[HIGHLIGHT]eşli oyun[/HIGHLIGHT]” hakkında çok şey duydum. Kendi gözlerimle görmek istiyorum, HEMEN.',
    'These waters so perfectly reflect whatever looks down upon them they are said to reveal hidden and even uncomfortable truths - that things are seen as they truly are, instead of what they appear to be, as if it were a mirror with a mind of its own.':'Bu sular, üzerlerine eğilen her şeyi kusursuzca yansıtır. Gizli, hatta rahatsız edici gerçekleri ortaya çıkardıkları söylenir. Kendi aklı olan bir ayna gibi, görünüşü değil gerçeği gösterirler.',
    "Remember, you're not a mannequin, but a muse!":'Unutma, sen bir vitrin mankeni değil, ilham perisisin!',
    'Deluxe Edition Level':'Deluxe Sürüm Bölümü',
    'Do you really want to exit the current level?':'Bu bölümden çıkılsın mı?',
    'The magic of early Teensie fashion unleashed!':'Eski Teensy modasının sihri yeniden hayat buluyor!',
    'Complete an Old Deep Nightmare Challenge after having collected all the 1UPs of the level':'Bir Eski Derin Kâbus sınavında tüm ekstra canları topla ve bölümü bitir.',
    "This icon shows that your progress is being saved. Don't quit or turn off the power while it's visible.":'Bu simge ilerlemenin kaydedildiğini gösterir. Simge görünürken oyundan çıkma veya cihazı kapatma.',
    'Sync the presentation of a new frame to every second monitor refresh':'Her iki ekran yenilemesinde bir yeni kare göster.',
    'Volcanos are not "safe", but they are certainly safer without [HIGHLIGHT]Dark Creatures[/HIGHLIGHT].':'Volkanlar zaten pek güvenli sayılmaz. Ama [HIGHLIGHT]Karanlık Yaratıklar[/HIGHLIGHT] olmayınca daha güvenliler.',
    'You won a Hat during a Demon Showdown or an Old Deep Nightmare trial with a modifier.':"Bir İblis Düellosu'nda veya değiştirici etkinken bir Eski Derin Kâbus sınavında Şapka kazandın.",
    'Naturally, I made my own pilgrimage, which ultimately led me to the master mattress-makers of Mount Elysium.':"Ben de kalkıp kendi yolculuğuma çıktım. Sonunda [HIGHLIGHT]Elysium Dağı[/HIGHLIGHT]'ndaki yatak ustalarına ulaştım.",
    'And all to a brutal soundtrack of feral, ear-frazzling riffs, killer grooves, and raw, animalistic bass lines.':'Bütün bunlara kulakları çınlatan vahşi gitar riffleri, sıkı ritimler ve hayvani baslar eşlik ediyor.',
    '…to "sleep as if on a cloud" is not some sublime wish. For a blessed few, it is COMMONPLACE.':'…“bulutların üstünde uyumak” boş bir hayal değil. Birkaç şanslı kişi için bu İŞTEN BİLE DEĞİL.',
    "So! You're looking for boundary-pushing ways to challenge fashion orthodoxies while making a powerful statement on what it means to be a hero…":'Demek hem moda alışkanlıklarını sarsmak hem de kahraman olmanın ne demek olduğunu herkese göstermek istiyorsun…',
    "They oughta've stripped him a' the title after Mystic Mania. He threw chili sauce in El Enmascarado's eyes!":"Mistik Çılgınlık'tan sonra unvanını elinden almalıydılar. El Enmascarado'nun gözüne acı sos sıktı!",
    'They curated a pop-up exhibit to honor you, Wahoo! The Surprising Life and Times of Rayman and Friends, an Emotionally Honest Retrospective.':'Onuruna geçici bir sergi açtılar! Adı “Rayman ve Dostlarının Şaşırtıcı Hayatı: Duygulara Dürüst Bir Bakış”.',
    'So! Visit the Tree of Tranquility, or remain here to help our Teensie friends. The choice is yours—you may travel back and forth freely.':"Ee, Huzur Ağacı'na gidebilir ya da burada kalıp Teensy dostlarımıza yardım edebilirsin. Seçim senin. İstediğin zaman gidip gelebilirsin.",
    "You have me to thank for getting ya' fit for [HIGHLIGHT]Nightmare trials[/HIGHLIGHT]. You're welcome.":'[HIGHLIGHT]Kâbus sınavlarına[/HIGHLIGHT] benim sayemde hazırsın. Rica ederim.',
    "My kingly authority doesn't extend to the [HIGHLIGHT]Land of the Livid Dead[/HIGHLIGHT], unfortunately.":"Ne yazık ki kraliyet yetkim [HIGHLIGHT]Öfkeli Ölüler Diyarı[/HIGHLIGHT]'na uzanmıyor.",
    'This portal is the gateway to the [HIGHLIGHT]Land of the Livid Dead[/HIGHLIGHT]. Betilla is one of only a few who possesses the magic to unlock it.':"Bu geçit, [HIGHLIGHT]Öfkeli Ölüler Diyarı[/HIGHLIGHT]'na açılıyor. Onu açabilecek sihre sahip birkaç kişiden biri Betilla.",
    'Player {0} has disconnected. Please reconnect.':'{0}. oyuncunun bağlantısı kesildi. Lütfen yeniden bağlan.',
    'Spoiled Rotten - Invaded':'Şımarıklığın Dibi - İstila',
    'DEMON SHOWDOWN LEADERBOARD':'İBLİSLER DÜELLOSU SIRALAMASI',
    "Complete U Can't Touch This.":'“Bana Dokunamazsın” bölümünü bitir.',
    'GO TO THE TREE OF TRANQUILITY':"HUZUR AĞACI'NA GİT",
    'Lums, schlums! Open the shop!':'Lum mum umurumda değil! Dükkânı aç!',
    'Traditional Chinese description':'Geleneksel Çince açıklaması',
    'There are jelly beans in the pockets.':'Ceplerinde jelibon var.',
    'For when you feel spunky and diabolical.':'Kendini yaramaz ve şeytani hissettiğin günler için.',
    "You didn't collect enough Lums. Try again!":'Yeterince Lum toplamadın. Yeniden dene!',
    'That Hat belongs in the Cave of Trials HOF.':"O şapka Sınavlar Mağarası'nın Onur Listesi'ne yakışır.",
    'I see much from my perch atop the [HIGHLIGHT]Tree of Tranquility[/HIGHLIGHT], yet there are some outcomes that are uncertain, even to me.':"[HIGHLIGHT]Huzur Ağacı[/HIGHLIGHT]'nın tepesinden çok şey görüyorum. Yine de benim bile sonucunu kestiremediğim şeyler var.",
    '…except in your case! You earned every medal and cup and own EVERY piece designed by [HIGHLIGHT]Victor Velour[/HIGHLIGHT]. What a performance!':"…senin dışında! Bütün madalyaları ve kupaları kazandın. [HIGHLIGHT]Victor Velour[/HIGHLIGHT]'un tasarladığı HER parça sende. Ne performans!",
    'Do not take my word for it, however. [HIGHLIGHT]Mount Elysium[/HIGHLIGHT]—and the most restful, deep-stage sleep of your life—is just a portal away.':'Benim sözüme güvenmekle kalma. [HIGHLIGHT]Elysium Dağı[/HIGHLIGHT] ve hayatının en derin, dinlendirici uykusu bir geçit ötede.',
    'Though perhaps you are curious as to the [HIGHLIGHT]Stinkbog[/HIGHLIGHT]—the neighboring realm your dragons took you through during the flight…':"Belki uçarken ejderhalarınızın sizi içinden geçirdiği komşu diyarı, [HIGHLIGHT]Kokar Bataklık[/HIGHLIGHT]'ı merak ediyorsunuzdur…",
    'My Brave Heroes, you have been burdened with a difficult task. As the protector of the [HIGHLIGHT]Glade of Dreams[/HIGHLIGHT], I cannot sit idly by.':"Cesur kahramanlarım, omuzlarınıza ağır bir görev yüklendi. [HIGHLIGHT]Düşler Diyarı[/HIGHLIGHT]'nın koruyucusu olarak eli kolu bağlı duramam.",
    'I scored 2,876,321 goals in my career. After my last match, my fans carried me through the Glade chanting, "Van-da-lo! Van-da-lo!"':'Kariyerimde 2.876.321 gol attım. Son maçımın ardından seyirciler beni omuzlarda taşıdı. Bütün diyar “Van-da-lo! Van-da-lo!” diye inledi!',
    "A special Lum holiday? That's the third one this month alone!":'Lumlara özel tatil mi? Bu ayki üçüncü tatil bu!',
    'Enough already! The Bubble Dreamer put out the alarm- the Old Teensie Kingdom is in trouble!':"Yeter artık! Düş Köpükçüsü alarm verdi. Eski Teensy Krallığı'nın başı dertte!",
    'It is not merely a handful of adversaries that have been corrupted. Here, the entire REALM has been defiled.':'Karanlığa kapılan bir avuç düşmanla kalmadık. Burada BÜTÜN DİYAR karanlığa bulandı.',
    "Oh…I'm afraid I'll need some new Lum assistants before I can help you. I appear to have driven mine off…again.":'Ah… Korkarım sana yardım etmeden önce yeni Lum yardımcıları bulmam gerek. Eskilerini kaçırmışım galiba… yine.',
    "Enough yammerin'! I want a warm up of a hundred fingertip pushups, then it's time to pick your first trial!":'Çene çalmak yok! Isınmak için parmak uçlarında yüz şınav çek. Sonra ilk sınavını seç!',
    'It is why I am granting you access to my personal spa—er…aside from the predawn hours, when I bathe "au natural".':'O yüzden özel kaplıcamı kullanmana izin veriyorum. Şey… gün doğmadan önce hariç. O saatlerde çıplak yıkanırım.',
    "From thy lips to mine ancestor's ears, Grand Minimus! I strive always to make proud the mournful memory of my tribe.":'Sözlerini atalarım duysun, Grand Minimus! Kabilemin kederli hatırasına layık olmak için hep çabalıyorum.',
    "This nice guy is Rayman's best friend! He always follows Rayman on his adventures as long as there's something to eat!":"Bu iyi kalpli dost Rayman'ın en yakın arkadaşı! Yiyecek bir şey olduğu sürece Rayman'ın bütün maceralarına katılır!",
    '[m:1] minutes left before the end of the challenge. Hurry up!':'Mücadelenin bitmesine [m:1] dakika kaldı. Acele et!',
    'Send friend requests by selecting Challengers on the leaderboard screen.':'Skor tablosunda rakipleri seçip arkadaşlık isteği gönder.',
    'The game is already running.':'Oyun zaten çalışıyor.',
    "You didn't save the last Teensy, try again!":"Son Teensy'yi kurtaramadın. Yeniden dene!",
    "Player [NewPlayer]'s control has been set to default.":'[NewPlayer] adlı oyuncunun tuşları varsayılana döndü.',
    'Communications with the Wii Remote have been interrupted.':'Wii kumandasının bağlantısı kesildi.',
    "Player [NewPlayer]'s control has been set to Keyboard.":'[NewPlayer] adlı oyuncu klavyeyle oynayacak.',
    'You need to reach level [m:1] to be able to play the Challenge.':'Bu mücadeleye girmek için [m:1]. seviyeye ulaşmalısın.',
    'Congratulations! You saved all the Teensies! Well done little one!':"Tebrikler! Bütün Teensy'leri kurtardın. Aferin, ufaklık!",
    'You must be connected to the internet before you can play the challenges.':'Mücadeleleri oynamak için internete bağlanmalısın.',
    "Player [NewPlayer]'s controls have been set to controller [NewController].":'[NewPlayer] adlı oyuncu [NewController] ile oynayacak.',
    'Pull a turnip out of the ground with a crush attack, then hit it with a jump kick':'Ezme saldırısıyla bir şalgamı yerden çıkar, sonra havada tekmele',
    "[Laughing] That's right!":'[Güler] Aynen öyle!',
    'Calming biscuits! [chewing sound]':'Sakinleştirici kurabiye! [Çiğneme sesi]',
    '[cough] Listen up!':'[Öksürür] Dinleyin!',
    '[Minus Button Link] to Restart':'Yeniden başlatmak için [Minus Button Link]',
    'Add [Network account ID] as friend?':'[Network account ID] arkadaş listene eklensin mi?',
    'Select to enable frame generation\r\n\r\n&lt;color name="Menu Yellow"&gt;Off:&lt;/color&gt; Frame generation is disabled\r\n&lt;color name="Menu Yellow"&gt;2x:&lt;/color&gt; Frame generation is enabled and will generate an extra frame to increase FPS by up to 2x\r\n&lt;color name="Menu Yellow"&gt;3x:&lt;/color&gt; Frame generation is enabled and will generate two extra frames to increase FPS by up to 3x\r\n&lt;color name="Menu Yellow"&gt;4x:&lt;/color&gt; Frame generation is enabled and will generate three extra frames to increase FPS by up to 4x':
        'Kare üretimini seç\r\n\r\n&lt;color name="Menu Yellow"&gt;Kapalı:&lt;/color&gt; Kare üretimi kapalı.\r\n&lt;color name="Menu Yellow"&gt;2x:&lt;/color&gt; FPS\'yi 2 katına kadar çıkarmak için bir ek kare üretilir.\r\n&lt;color name="Menu Yellow"&gt;3x:&lt;/color&gt; FPS\'yi 3 katına kadar çıkarmak için iki ek kare üretilir.\r\n&lt;color name="Menu Yellow"&gt;4x:&lt;/color&gt; FPS\'yi 4 katına kadar çıkarmak için üç ek kare üretilir.',
    'Upscaling graphics to your output resolution\r\n\r\n&lt;color name="Menu Yellow"&gt;Off:&lt;/color&gt; No upscaling will be used and the screen will be rendered at native output resolution\r\n&lt;color name="Menu Yellow"&gt;Fixed:&lt;/color&gt; Upscaling is based on a fixed rendering resolution to the native output resolution. Which fixed scaling is used is decided by the scaling quality\r\n&lt;color name="Menu Yellow"&gt;Biased:&lt;/color&gt; Upscaling based on the fixed rendering solution, but in addition is biased towards a 4k output resolution':
        'Görüntüyü çıkış çözünürlüğüne ölçekle\r\n\r\n&lt;color name="Menu Yellow"&gt;Kapalı:&lt;/color&gt; Ölçekleme yapılmaz. Görüntü, ekranın çıkış çözünürlüğünde oluşturulur.\r\n&lt;color name="Menu Yellow"&gt;Sabit:&lt;/color&gt; Görüntü sabit bir çözünürlükten ekran çözünürlüğüne ölçeklenir. Başlangıç çözünürlüğünü ölçekleme kalitesi belirler.\r\n&lt;color name="Menu Yellow"&gt;4K öncelikli:&lt;/color&gt; Sabit ölçekleme kullanılır ve 4K çıkış çözünürlüğüne öncelik verilir.',
    'Sync the display to the refresh rate of the monitor\r\n\r\n&lt;color name="Menu Yellow"&gt;Off:&lt;/color&gt; Does not sync the presentation of frames with the refresh rate of the monitor.\r\n&lt;color name="Menu Yellow"&gt;On:&lt;/color&gt; Sync the presentation of a new frame to the next monitor refresh.\r\n&lt;color name="Menu Yellow"&gt;Half-rate:&lt;/color&gt; Sync the presentation of a new frame to every second monitor refresh.\r\n&lt;color name="Menu Yellow"&gt;Third-rate:&lt;/color&gt; Sync the presentation of a new frame to every third monitor refresh.\r\n&lt;color name="Menu Yellow"&gt;Quarter-rate:&lt;/color&gt; Sync the presentation of a new frame to every fourth monitor refresh.':
        'Kareleri ekranın yenileme hızıyla eşitle\r\n\r\n&lt;color name="Menu Yellow"&gt;Kapalı:&lt;/color&gt; Kareler ekranın yenileme hızıyla eşitlenmez.\r\n&lt;color name="Menu Yellow"&gt;Açık:&lt;/color&gt; Her yeni kare ekranın bir sonraki yenilemesinde gösterilir.\r\n&lt;color name="Menu Yellow"&gt;Yarı hız:&lt;/color&gt; Her iki ekran yenilemesinde bir yeni kare gösterilir.\r\n&lt;color name="Menu Yellow"&gt;Üçte bir hız:&lt;/color&gt; Her üç ekran yenilemesinde bir yeni kare gösterilir.\r\n&lt;color name="Menu Yellow"&gt;Dörtte bir hız:&lt;/color&gt; Her dört ekran yenilemesinde bir yeni kare gösterilir.',
    'Kung Foot is life!':'Kung Foot hayattır!',
    'Kung Foot is Life!':'Kung Foot hayattır!',
    'Kung Foot is Life':'Kung Foot Hayattır',
    'Restart challenge':'Mücadeleyi yeniden başlat',
    'Restart Challenge':'Mücadeleyi yeniden başlat',
    'RESTART CHALLENGE':'MÜCADELEYİ YENİDEN BAŞLAT',
    'Restart level':'Bölümü yeniden başlat',
    'Restart Level':'Bölümü yeniden başlat',
    'RESTART LEVEL':'BÖLÜMÜ YENİDEN BAŞLAT',
    'Restart match':'Maçı yeniden başlat',
    'Restart Match':'Maçı yeniden başlat',
    'RESTART MATCH':'MAÇI YENİDEN BAŞLAT',
    'Enemies Beaten':'Yenilen düşmanlar',
    'Enemies beaten':'Yenilen düşmanlar',
    'Enemies\nbeaten':'Yenilen\ndüşmanlar',
    "Let's GO!":'Haydi!',
    "Let's go.":'Haydi gidelim.',
    'Daily Extreme Challenge':'Zorlu Günlük Mücadele',
    'Daily Extreme\nChallenge':'Zorlu Günlük\nMücadele',
    'Weekly Extreme Challenge':'Zorlu Haftalık Mücadele',
    'Weekly Extreme\nChallenge':'Zorlu Haftalık\nMücadele',
    'Save for Later':'Sonraya sakla',
    'Save for later':'Sonraya sakla',
    'Golden Goal':'Altın Gol',
    'Golden Goal!':'Altın Gol!',
    'You won your 50th Diamond or Gold Hat':'50. Elmas veya Altın Şapkanı kazandın!',
    'You won your 50th Diamond or Gold Hat!':'50. Elmas veya Altın Şapkanı kazandın!',
    'Go as far as you can.':'Gidebildiğin kadar uzağa git!',
    'Go as far as you can!':'Gidebildiğin kadar uzağa git!',
    'Peaceful Night':'Huzurlu Gece',
    'Peaceful night':'Huzurlu Gece',
    'Earn all Trophies in the game.':'Oyundaki tüm kupaları kazan.',
    'Earn ALL trophies in the game.':'Oyundaki tüm kupaları kazan.',
    'The Iron Shell':'Demir Kabuk',
    'THE IRON SHELL':'DEMİR KABUK',
    'The Stinkbog':'Kokar Bataklık',
    'THE STINKBOG':'KOKAR BATAKLIK',
    'Loading…':'Yükleniyor…',
    'Weekly Challenge':'Haftalık Mücadele',
    'Weekly\nChallenge':'Haftalık\nMücadele',
    'Daily Challenge':'Günlük Mücadele',
    'Daily\nChallenge':'Günlük\nMücadele',
    'Redeem Code':'Kodu kullan',
    'Redeem code':'Kodu kullan',
    'SWAP!':'DEĞİŞTİR!',
    'Time-out Duration':'Mola süresi',
    'Time-Out Duration':'Mola süresi',
    'PAUSE MENU':'DURAKLATMA MENÜSÜ',
    'Pause Menu':'Duraklatma Menüsü',
    'MYSTIC MESA':'GİZEMLİ PLATO',
    'DOUBLE JUMP':'ÇİFT ZIPLAMA',
    'DOUBLE JUMP!':'ÇİFT ZIPLAMA',
    'Save the Teensies!':"Teensy'leri kurtar!",
    'SAVE THE TEENSIES!!':"TEENSY'LERİ KURTAR!",
    'What the Duck':'Bu Ne Ördek?',
    'What the Duck?':'Bu Ne Ördek?',
    'Red Team Wins!':'Kırmızı takım kazandı!',
    'Red team wins!':'Kırmızı takım kazandı!',
    'How To Shoot Your Dragon':'Ejderhanla Nasıl Ateş Edersin?',
    'How to Shoot your Dragon':'Ejderhanla Nasıl Ateş Edersin?',
    'TOP PLAYERS':'EN İYİ OYUNCULAR',
    'Top Players':'En İyi Oyuncular',
    'Wrestling with a Giant':'Devle Güreş',
    'Wrestling with a Giant!':'Devle Güreş',
    'Reset':'Sıfırla',
    'Shadow Quality':'Gölge Kalitesi',
    'Shadow quality':'Gölge Kalitesi',
    'Quit GameShare':"GameShare'den çık",
    'QUIT GAMESHARE':"GAMESHARE'DEN ÇIK",
    'Congratulations! You reached Level {0} in the Cave of Trials.':"Tebrikler! Sınavlar Mağarası'nda {0}. seviyeye ulaştın!",
    'Congratulations! You reached Level {0} in the Cave of Trials!':"Tebrikler! Sınavlar Mağarası'nda {0}. seviyeye ulaştın!",
    'Prematch menu':'Maç Öncesi Menüsü',
    'PREMATCH MENU':'MAÇ ÖNCESİ MENÜSÜ',
    'Beaten':'Geçildi',
    'Once Upon a Time':'Bir Varmış Bir Yokmuş',
    'Once upon a Time':'Bir Varmış Bir Yokmuş',
    'SIGH…':'OF…',
    'YAWN.':'Esner.',
    'Oh, my…':'Aman…',
    'Wall Run':'Duvarda Koşu',
    'Gulp!':'Yutkunur.',
    'GULP!':'Yutkunur.',
    'Calming biscuits?':'Sakinleştirici kurabiye mi?',
    'Calming biscuits! ':'Sakinleştirici kurabiye!',
    'Win one Kung Foot game':'Bir Kung Foot maçı kazan',
    'Win one Kung Foot game!':'Bir Kung Foot maçı kazan',
    'Win a Bronze cup at the end of a Challenge':'Bir mücadeleyi Bronz Kupa ile bitir',
    'Win a Bronze cup at the end of a Challenge.':'Bir mücadeleyi Bronz Kupa ile bitir',
    'Win a Silver cup at the end of a Challenge':'Bir mücadeleyi Gümüş Kupa ile bitir',
    'Win a Silver cup at the end of a Challenge.':'Bir mücadeleyi Gümüş Kupa ile bitir',
    'Win a Gold cup at the end of a Challenge':'Bir mücadeleyi Altın Kupa ile bitir',
    'Win a Gold cup at the end of a Challenge.':'Bir mücadeleyi Altın Kupa ile bitir',
    'Messing around in the\nMain Menu':'Ana menüde\ngeziniyor',
    'Messing around in the Main Menu':'Ana menüde geziniyor',
    'Taking a walk in the\nGallery of Legends!':"Efsaneler Galerisi'nde\ngeziyor!",
    'Taking a walk in the Gallery of Legends!':"Efsaneler Galerisi'nde geziyor!",
    'On a rescue mission in\nTeensies in Trouble!':"Teensy'lerin Başı Dertte'de\nkurtarma görevinde!",
    'On a rescue mission in Teensies in Trouble!':"Teensy'lerin Başı Dertte'de kurtarma görevinde!",
    'Flying and gliding in\nToad Story!':"Kurbağa Hikâyesi'nde\nuçup süzülüyor!",
    'Flying and gliding in Toad Story!':"Kurbağa Hikâyesi'nde uçup süzülüyor!",
    'Partying in Fiesta de\nlos Muertos!':"Ölüler Bayramı'nda\neğleniyor!",
    'Partying in Fiesta de los Muertos!':"Ölüler Bayramı'nda eğleniyor!",
    'Feeling epic in\nOlympus Maximus!':"Olympus Maximus'ta kendini\ntanrılar gibi hissediyor!",
    "Rockin' it in\nLiving Dead Party!":"Yaşayan Ölüler Partisi'nde\nortalığı sallıyor!",
    "Rockin' it in Living Dead Party!":"Yaşayan Ölüler Partisi'nde ortalığı sallıyor!",
    'Choosing a Hero in\nthe Gallery of Heroes!':"Kahramanlar Galerisi'nde\nkahraman seçiyor!",
    'Choosing a Hero in the Gallery of Heroes!':"Kahramanlar Galerisi'nde kahraman seçiyor!",
    'Kicking and jumping\nin a Kung Foot game!':'Kung Foot maçında\nzıplayıp topa vuruyor!',
    'Kicking and jumping in a Kung Foot game!':'Kung Foot maçında zıplayıp topa vuruyor!',
    'Competing like crazy\nin the Challenges!':'Mücadelelerde\nçılgın gibi yarışıyor!',
    'Feeling nostalgic in\nBack to Origins!':"Origins'e Dönüş'te\neski günleri anıyor!",
    'Feeling nostalgic in Back to Origins!':"Origins'e Dönüş'te eski günleri anıyor!",
    'Checking how the\nCreatures are doing!':'Yaratıkların durumuna\nbakıyor!',
    'Checking how the Creatures are doing!':'Yaratıkların durumuna bakıyor!',
    'Sleeping maybe?\nDefinitely not playing...':'Belki uyuyordur?\nOyun oynamadığı kesin…',
    'Player is browsing\nUplay':"Uplay'de\ngeziniyor",
    'Player is browsing Uplay':"Uplay'de geziniyor",
    'Level 5 already? I gotta make these harder.':'Şimdiden 5. seviye mi? Bu sınavları zorlaştırmam gerek.',
    'Mariachi Madness! 8-Bit':'Mariachi Çılgınlığı! 8 Bit',
    "Player 1 is about to enter a single-player challenge. The other players won't be able to join.":'1. oyuncu tek kişilik bir mücadeleye giriyor. Diğer oyuncular katılamaz.',
    '6,000 Feet Under':'6.000 Fit Derinde',
    'Amazing, you saved this world from the Nightmares!\nYou really deserve these 5 lucky tickets!':'Harika, bu dünyayı kâbuslardan kurtardın!\nBu 5 şans biletini sonuna kadar hak ettin!',
    "You did it! You defeated the five Dark Teensies! We won't be seeing them for a very long time! Here are 10,000 Lums to celebrate!":"Başardın! Beş Karanlık Teensy'yi de yendin. Onları uzun süre görmeyeceğiz! Kutlamak için 10.000 Lum senin!",
    'Rescue the 10 princesses':'10 prensesi kurtar',
    'This sign shows you how many Teensies you saved in this painting.  The Queen and King are always in secret cells. 3 cups are linked to the Teensies you saved.':'Bu tabela, tabloda kaç Teensy kurtardığını gösterir. Kral ve kraliçe her zaman gizli hücrelerdedir. Kurtardığın Teensy sayısına göre 3 kupa kazanabilirsin.',
    'Sneaking in 20,000\nLums under the Sea!':'Denizler Altında 20.000 Lum\nbölümüne gizlice gir!',
    '2,000 additional Lums for you...':'2.000 Lum daha senin…',
    '5,000 additional Lums for you...':'5.000 Lum daha senin…',
    'Sneaking in 20,000 Lums under the Sea!':'Denizler Altında 20.000 Lum bölümüne gizlice gir!',
    'Play 10 paintings with 10 different characters':'10 farklı karakterle 10 tablo oyna',
    'In each world, you will find several paintings, a Boss to defeat, 2 princesses to rescue and special Invasion paintings.':'Her dünyada birkaç tablo, yenilecek bir bölüm sonu düşmanı, kurtarılacak 2 prenses ve özel İstila tabloları var.',
    '6,000 additional Lums for you...':'6.000 Lum daha senin…',
    '9,000 additional Lums for you...':'9.000 Lum daha senin…',
    "A Hero cannot rise to the occasion on an empty stomach. I urge you to help yourself to my food stores anytime you wish.":"Kahraman dediğin aç karnına iş göremez. Ne zaman istersen erzakımdan alabilirsin.",
    "How about we sit down over a nice bowl of worms and talk it out?":"Bir kâse solucan alıp oturalım da şu işi konuşup çözelim, ne dersin?",
    "Think you're ready for one of my WEEKLY Trials, eh?":"HAFTALIK sınavlarımdan birine hazır olduğunu mu sanıyorsun, ha?",
    "AT LAST, THE GLADE OF DREAMS WILL SEE WHAT THEIR SO-CALLED CHAMPION IS REALLY MADE OF!":"SONUNDA DÜŞLER DİYARI, SÖZDE ŞAMPİYONUNUN NELER YAPABİLDİĞİNİ GÖRECEK!",
    "I would join you but I just put a fresh batch of calming biscuits in the oven. Good luck!":"Sana katılırdım ama fırına daha yeni bir tepsi sakinleştirici kurabiye attım. Bol şans!",
    "I anoint these beasts our royal steads!":"Bu yaratıkları kraliyet bineklerimiz ilan ediyorum!",
    "You cast me aside - left me behind for one grand adventure after another, until I all but disappeared!":"Beni bir kenara attın! Bir maceradan ötekine koşarken hep geride bıraktın. Öyle ki neredeyse yok oldum!",
    "Certifiably jacked and athletically stacked! Oh, yeah, baby!":"Kas desem var, çeviklik desem var! İşte bu, bebeğim!",
    "I think the fact that it's called the \"[HIGHLIGHT]Stinkbog[/HIGHLIGHT]\" tells you plenty.":"Adının “[HIGHLIGHT]Kokar Bataklık[/HIGHLIGHT]” olması yeterince açıklayıcı bence.",
    "Nobody has tried this challenge yet, be the first!":"Bu mücadeleyi henüz kimse denemedi. İlk sen ol!",
    "This Teensy lives inside a cave on top of a high mountain. As you can guess, he doesn't see many folk up there... This may explain his strange outfit.":"Bu Teensy yüksek bir dağın tepesindeki mağarada yaşıyor. Tahmin edeceğin gibi orada pek kimseyle karşılaşmıyor… Tuhaf kıyafetinin sebebi bu olabilir.",
    "It's a Teensy, not fishing bait. Murfy! Cut the rope to set him free!":"Bu balık yemi değil, bir Teensy! Murfy, ipi kes de kurtulsun!",
    "Go as far as you can.\nYou have [m:1] seconds!":"Gidebildiğin kadar uzağa git.\n[m:1] saniyen var!",
    "Congratulations [C:ffc0ffc0][fx:playerName][m:1][fx:][C:]\nYou just reached \nthe [m:2][m:3]!\nCelebrate with these [m:4] Lums!":"Tebrikler, [C:ffc0ffc0][fx:playerName][m:1][fx:][C:]!\nYeni derecen \n[m:2][m:3]!\nKutlamak için [m:4] Lum senin!",
    "Please wait while the challenge is downloading.":"Mücadele indiriliyor. Lütfen bekle.",
    "Altitude Quickness - [C:FFE16CD9]Invaded[C:]":"Yüksekte Hız - [C:FFE16CD9]İstila[C:]",
    "What the Duck? - [C:FFE16CD9]Invaded[C:]":"Bu Ne Ördek? - [C:FFE16CD9]İstila[C:]",
    "Swarmed and Dangerous - [C:FFE16CD9]Invaded[C:]":"Tehlikeli Sürü - [C:FFE16CD9]İstila[C:]",
    "Oops, something went wrong in the generation of the level. Please try again later!":"Bölüm oluşturulurken bir sorun çıktı. Daha sonra tekrar dene!",
    "Competing like crazy in the Challenges!":"Mücadelelerde çılgın gibi yarışıyor!",
    "Enter the castle in Once upon a Time":"“Bir Varmış Bir Yokmuş” bölümündeki kaleye gir",
    'Tips for use of video games to reduce epileptic seizures and other health concerns:\r\n• Consult your doctor before playing if you have serious medical conditions, if you are pregnant or elderly, or if you have an implanted medical device\r\n• Avoid playing when you are sick, tired, and/or under the influence of medicine or drugs\r\n• Keep your eyes as far away as possible from the screen\r\n• Do not use earphones at a high volume as hearing loss may occur\r\n• Play in a comfortable posture to avoid numbness, stiffness or other discomfort\r\n• Take regular breaks during play sessions. The length and frequency of necessary breaks may vary from one person to another\r\n• Stop playing if you are experiencing any discomfort':
        'Epileptik nöbet ve diğer sağlık sorunları riskini azaltmak için oyun oynarken şunlara dikkat edin:\r\n• Ciddi bir sağlık sorununuz varsa, hamileyseniz, ileri yaştaysanız veya vücudunuza yerleştirilmiş bir tıbbi cihazınız varsa oynamadan önce doktorunuza danışın.\r\n• Hastayken, yorgunken ya da ilaç veya uyuşturucu etkisi altındayken oynamaktan kaçının.\r\n• Ekrandan mümkün olduğunca uzakta durun.\r\n• İşitme kaybına yol açabileceğinden kulaklıkla yüksek sesle dinlemeyin.\r\n• Uyuşma, tutulma ve başka rahatsızlıkları önlemek için rahat bir pozisyonda oynayın.\r\n• Oynarken düzenli aralar verin. Araların süresi ve sıklığı kişiden kişiye değişebilir.\r\n• Herhangi bir rahatsızlık hissederseniz oynamayı bırakın.',
    "Failed to read versionable from buffer {0}":"{0} tamponundaki sürümlü veri okunamadı",
    "Bounce on the Drum to be propelled in the air":"Havaya fırlamak için davulun üzerinde zıpla",
    "Visit the [HIGHLIGHT]Boutique Magique[/HIGHLIGHT] to swap to another hero: give it a try!":
        "Kahraman değiştirmek için [HIGHLIGHT]Sihirli Dükkân[/HIGHLIGHT]'a uğra. Bir dene!",
    "Stick the Fairy Radiance on an enemy":"Peri Işıltısı'nı bir düşmana yapıştır",
    "RAYMAN! WHERE DID YOU G- Oh…sorry, Rayman.":"RAYMAN! NEREYE GİTTİ— Aa… kusura bakma, Rayman.",
    "She has been corrupted, and the realm is not safe until she can be brought to her senses. It is of grave importance you do so.":
        "O karanlığın etkisine girdi. Aklı başına gelene kadar diyar güvende olmayacak. Onu kendine getirmen çok önemli.",
    "Worry not—no corruption lies within, and there are no Teensies in need of rescuing—unless it is from overexcitement.":
        "Merak etme. İçeride karanlığın izi yok. Heyecandan başı dönenleri saymazsak kurtarılmayı bekleyen Teensy de yok.",
    "The only trials I don't get—ones for namby-pamby cream puffs!":
        "Bir tek mızmız sümsüklere göre olan sınavları anlamıyorum!",
    "Watch yourself—I mean it. The mind at work behind these…Well, I can only do so much to help.":
        "Kendine dikkat et, ciddiyim. Bütün bunları tasarlayan akıl… Neyse, benim de yardımım bir yere kadar.",
    "Wonderful news—ALL the Teensies of this realm are now freed from captivity.":
        "Harika haber! Bu diyardaki BÜTÜN Teensy'ler artık özgür.",
    "A lack of corrupted energy is TOTALLY a good look for you, Grundy!":
        "Karanlık enerji olmayınca sana ÇOK daha iyi bir hava gelmiş, Grundy!",
    "Scratch a lucky ticket to win your first [C:fff34701]Back to Origins[C:] painting!":
        "İlk [C:fff34701]Origins'e Dönüş[C:] tablonu kazanmak için bir şans bileti kazı!",
    "CLOSED?! It can't be closed!":"KAPALI MI?! Kapalı olamaz!",
    "I hear you have been busy! Remember, work-life balance is important.":
        "Çok meşgulmüşsün, duydum! İşi ve hayatı dengede tutmayı unutma.",
    "Congrats! You won a Silver Hat!":"Tebrikler! Gümüş Şapka kazandın!",
    "Have you been completing lots of Challenges lately? You look quite strapping.":
        "Son zamanlarda bol bol mücadele mi bitirdin? Pek dinç görünüyorsun.",
    "Stay away from those calming biscuits. Too many carbs.":
        "O sakinleştirici bisküvilerden uzak dur. Karbonhidratı çok fazla.",
    "Your friends know the rules, yes? Namely, that there are none.":
        "Arkadaşların kuralları biliyor, değil mi? Yani kural olmadığını.",
    "Challenge expired! You will be brought back to the Cave of Trials.":
        "Mücadelenin süresi doldu! Sınavlar Mağarası'na döneceksin.",
    "Why… it's like looking in a mirror!":"Aa… Sanki aynaya bakıyorum!",
    "Tradition meets artisanship. Vamos de fiesta!":"Gelenekle ustalık buluşuyor. Haydi, eğlenceye!",
    "Congrats! You won a Diamond Hat!":"Tebrikler! Elmas Şapka kazandın!",
    "I don't decide what to curate. The pieces decide for me.":
        "Neyi sergileyeceğime ben karar vermem. Eserler kendi kendini seçer.",
    "Do not be quick to forget the realms, themselves! You might find that one or more still needs a Hero, after all.":
        "Diyarları öyle çabuk unutma! Belki hâlâ bir kahramana ihtiyacı olan vardır.",
    "It's how I go everywhere these days: hardly use magic anymore. Don't tell anyone!":
        "Bu aralar her yere böyle gidiyorum. Artık pek sihir kullanmıyorum. Kimseye söyleme!",
    "Murphy, our heroes have slept long enough. Go and find…":
        "Murphy, kahramanlarımız yeterince uyudu. Git ve bul…",
    "Ah! What of it? We are no cowards!":"Ah! Ne olmuş yani? Biz korkak değiliz!",
    "In time, Rayman, all will become clear. Until then, you and your friends should remain vigilant.":
        "Zamanla her şey anlaşılacak, Rayman. O zamana kadar sen ve arkadaşların tetikte olun.",
    "What a battle! I was glad to be able to catch the tail end of it.":
        "Ne savaştı ama! Sonuna yetiştiğime sevindim.",
    "Ah! I find the ocean air invigorating. Did you know it improves one's immune system? Think about it—when is the last time you caught a cold at the beach?":
        "Ah! Deniz havası insanı canlandırıyor. Bağışıklığı güçlendirdiğini biliyor muydun? Düşünsene, en son ne zaman plajda soğuk aldın?",
    "Buongiorno! I am Il Vandalo. In my day I was known as the most aggressive, some would say \"recklessly violent\", Kung Foot player of all time.":
        "Buongiorno! Ben Il Vandalo. Zamanında gelmiş geçmiş en sert Kung Foot oyuncusu olarak tanınırdım. Bazıları bana gözü dönmüş bile derdi.",
    "I am afraid you have not seen the last of it, however. It has been corrupted, and the Toads of the [HIGHLIGHT]Stinkbog[/HIGHLIGHT] are misled as a result.":
        "Korkarım bu iş burada bitmedi. Bir şey onu yozlaştırdı ve [HIGHLIGHT]Kokar Bataklık[/HIGHLIGHT]'ın Kurbağaları onun yüzünden yanlış yola saptı.",
    "You know, most who travel to Mount Elysiumare humbled by the experience. Myself? Quite the opposite.":
        "Elysium Dağı'na gidenlerin çoğu orada haddini öğrenir. Ben mi? Tam tersi.",
    "No doubt you are too awash with raw and relatable emotion to plot your next move. As such, let the World Mapbe your muse.":
        "Eminim duygu seline kapıldığın için sırada ne yapacağını bilemiyorsun. Bırak, Dünya Haritası sana ilham versin.",
    "If you long for a bit of gentle cleansing and moisturizing whilst on your adventures, the portal at my spa leads directly to the Stinkbog. Enjoy!":
        "Maceraya ara verip biraz arınmak ve cildini nemlendirmek istersen, kaplıcamdaki geçit doğruca Kokar Bataklık'a çıkar. Tadını çıkar!",
    "Always trying to go unnoticed, this not so mysterious hero is well known by everyone. People just pretend not to see him to be nice to him!":
        "Bu sözde gizemli kahraman hep fark edilmemeye çalışır, ama onu herkes tanır. İnsanlar onu kırmamak için görmemiş gibi yapar!",
    "Sleeping maybe? Definitely not playing...":"Belki uyuyordur? Oyun oynamadığı kesin…",
    "Crazy guy, crazy clothes. Convinced of his hero status and nobility, he's actually just another fashion victim set to struggle with the misadventures lying in store for him.":
        "Kıyafeti de kendisi gibi çılgın. Soylu bir kahraman olduğundan emin. Aslında başına gelecek belalardan sıyrılmaya çalışan bir moda kurbanı daha.",
    "Is fashion dangerous? It's certainly daring.":"Moda tehlikeli mi? Cesaret istediği kesin.",
    "Heroes are often stared at. Dress well!":"Bütün gözler kahramanların üzerinde. Şık giyin!",
    "Edgy and dark - the evil clone look is IN.":"Asi ve karanlık. Şu sıralar kötü klon görünümü moda!",
    "You are out of lives. Try Again!":"Canın kalmadı. Yeniden dene!",
    "Available from the Start - Nintendo Exclusive":"Başlangıçta açık - Nintendo'ya özel",
    "Let your wild side out with a \"bat crazy\" fit.":"Yarasa kostümünü giy, çılgın yanını göster!",
    "This can't be! We would have foreseen this…":"Bu olamaz! Bunu önceden görmüş olurduk…",
    "Saves oodles of time. You are welcome.":"Bir sürü zaman kazandırır. Rica ederim.",
    "…I simply cannot function at my usual peak performance.":"…Her zamanki gibi formumda olamıyorum, o kadar.",
    "Transcendental! Heartrending! A breathtaking emotional correspondence between maestro and audience—and that was just YOUR performance!":
        "Eşsizdi! Yürek burkucuydu! Üstatla seyirci arasında nefes kesen bir duygu alışverişi… Bu daha sadece SENİN gösterindi!",
    "Yeah, yeah, B.D.—just get to the part where you gave me permission to slap them awake, so's there's no hard feelings.":
        "Evet, evet, B.D. Tokatla uyandırmama izin verdiğin kısmı anlat da bana darılmasınlar.",
    "Aw, jeez. That's a LOTTA portals.":"Vay be. Bir sürü geçit var!",
    "Is this over my objection to clashing plaids?! …I liked the fur-lined loafers! Truly!":
        "Birbirine uymayan ekose desenlere itiraz ettim diye mi?! Kürk astarlı ayakkabılara bayıldım oysa! Gerçekten!",
    "You can relax all you want--I'M shakin' my groove thing.":"Sen dilediğin kadar dinlen. BEN dans etmeye gidiyorum!",
    "Now, you ready to get EXTREME or not?":"Ee, sınırları zorlamaya hazır mısın?",
    "One thing, though—Fairy Powerswon't work in the Cave.":"Yalnız bir şey var. Peri Güçleri mağarada işe yaramaz.",
    "This Teensy is a legendary wizard, so powerful and magical that he shines like the sun. When night falls you can't miss that guy!":
        "Bu Teensy efsanevi bir büyücü. Sihri öyle güçlü ki güneş gibi ışıldıyor. Gece olunca onu gözden kaçırmak imkânsız!",
    "Feeling epic in Olympus Maximus!":"Olympus Maximus'ta kendini tanrılar gibi hissediyor!",
    "Globox is Rayman's best friend! He'll follow him anywhere as long as there's something to eat! Always in for a laugh, he remains a solid sidekick with a powerful arm to deliver strong slaps to baddies.":
        "Globox, Rayman'ın en iyi arkadaşı. Yiyecek bir şey olduğu sürece onunla her yere gider! Kahkahaya her an hazır, güvenilir bir dost. Kötülere de esaslı bir tokat indirir.",
    "The Challenge is now over, come back for a new one.":"Mücadele sona erdi. Bir sonraki için tekrar gel.",
    "Complete the \"Dragon Slayer\" painting":"\"Ejderha Avcısı\" tablosunu bitir",
    "Complete the \"Dragon's Slayer\" painting":"\"Ejderha Avcısı\" tablosunu bitir",
    "Example given: “Teensies in Trouble”":"Örnek: “Teensy'lerin Başı Dertte”",
    "You need to be signed in to Xbox Live for this operation. Would you like to sign in now?":
        "Bu işlem için Xbox Live'da oturum açman gerekiyor. Şimdi oturum açılsın mı?",
    "Increase your Awesomeness level by winning cups in the Challenges or in the different worlds. Your awesomeness level shows the community how Awesome you are at this game! You will reach the next level in [m:1].":
        "Mücadelelerde veya farklı dünyalarda kupa kazanıp Ustalık seviyeni yükselt. Böylece herkes ne kadar iyi oynadığını görür! Sonraki seviyeye [m:1] kaldı.",
    "This player has reached the ultimate level of Awesomeness!":"Bu oyuncu en yüksek Ustalık seviyesine ulaştı!",
    "Communications with the Wii\u00a0U Pro Controller have been interrupted.":"Wii U Pro kumandasının bağlantısı kesildi.",
    "Bilinear":"Çift Doğrusal",
    "Bramble Beacon":"Diken Feneri",
    "Castle Rock":"Kalede Rock",
    "Fistnado":"Yumruk Hortumu",
    "Goth Teensy":"Gotik Teensy",
    "HDR UI Peak":"Arayüzün HDR tepe parlaklığı",
    "Hibbity Bibbity":"Abuk Sabuk",
    "Kung Fu Freebie":"Kung Fu Hediyesi",
    "Mystic Mesa":"Gizemli Plato",
    "Ninja Teensy":"Ninja Teensy",
    "Orb":"Küre",
    "Rayman Legends Retold - Fan Kit":"Rayman Legends Retold - Hayran Paketi",
    "STADIO PORTA DEL LUM":"PORTA DEL LUM STADYUMU",
    "Trowel Trooper":"Malalı Asker",
    "VSync":"Dikey Eşitleme",
    "Fab!":"Harika!",
    "GOLASSSOOOOOOO":"GOOOOOL!",
    "Harrumph!":"Hıh!",
    "Huff, huff!":"Of, puf!",
    "Huzzah!":"Yaşasın!",
    "Jab Jab Jab!":"Vur, vur, vur!",
    "Pow":"Pat!",
    "Slick!":"Çok havalı!",
    "Tsk. Tsk.":"Cık, cık.",
    "Yay, Grunderbite!":"Yaşasın, Grunderbite!",
    "Bounce Master":"Zıplama Ustası",
    "Dungeon Chase":"Zindanda Kovalamaca",
    "Dungeon Dash":"Zindanda Depar",
    "Golly G. Golem":"İyi Yürekli Golem",
    "Numpad":"Sayısal Tuş Takımı",
    "R Bumper":"RB",
    "Djibouti":"Cibuti",
    "Haiti":"Haiti",
    "Montenegro":"Karadağ",
    "Saint Vincent & the Grenadines":"Saint Vincent ve Grenadinler",
    "Skyward Sonata":"Göklere Sonat",
    "Stilt Breaker":"Sırık Kıran",
    "Swinging Caves":"Sallanan Mağaralar",
    "[fx:shiftYBig]A Teensy[fx:]":"[fx:shiftYBig]Bir Teensy[fx:]",
    "Press once to start shooting, press again to stop":"Ateş etmek için bir kez, durmak için tekrar bas",
    "Press once to start skipping, press again to stop":"Atlamaya başlamak için bir kez, durmak için tekrar bas",
    "Press once to start holding timer, press again to stop":"Sayacı başlatmak için bir kez, durdurmak için tekrar bas",
    "Press {0} to have heroes fly and damage enemies and objects":
        "Kahramanları uçurup düşmanlara ve nesnelere hasar vermek için {0} tuşuna bas.",
    "INPUT MODIFIERS":"TUŞ DAVRANIŞI",
    "Menu Action Press":"Menü işlemi: Bas",
    "Press to release Fairy Radiance":"Peri Işıltısı'nı salmak için bas",
    "Press to launch Fairy Blaze":"Peri Alevi'ni fırlatmak için bas",
    "A most formidable challenge lay ahead - keep your wits about you.":
        "Önünde zorlu bir sınav var. Gözünü dört aç.",
    "Keep an open mind. I worked hard on this one.":"Önyargılı olma. Buna çok emek verdim.",
    "The Ubisoft services are not available at this time. Please try again later.":
        "Ubisoft hizmetleri şu anda kullanılamıyor. Daha sonra tekrar dene.",
    "Ubisoft services are not available. Please try again later.":
        "Ubisoft hizmetleri kullanılamıyor. Daha sonra tekrar dene.",
    "Ubisoft servers are momentarily unavailable. Please retry later. For more information, visit":
        "Ubisoft sunucularına şu anda ulaşılamıyor. Daha sonra tekrar dene. Ayrıntılar için şu adresi ziyaret et:",
    "Having left the [HIGHLIGHT]Old Kingdom[/HIGHLIGHT] behind, Teensies discovered that this forest was infused with their magical energies. That, and their love of nature caused them to make this place their permanent home.":
        "Teensy'ler [HIGHLIGHT]Eski Krallık[/HIGHLIGHT]'tan ayrılınca bu ormanın kendi sihirleriyle dolu olduğunu keşfetti. Doğayı da çok sevdikleri için buraya yerleştiler.",
    "One day I shall deodorize the border between my kingdom and the [HIGHLIGHT]Stinkbog[/HIGHLIGHT].":
        "Bir gün krallığımla [HIGHLIGHT]Kokar Bataklık[/HIGHLIGHT] arasındaki sınırı o kokudan kurtaracağım.",
    "After dying a few times, a Golden Heart will spawn.\u00a0Upon being hit, the Golden Heart will turn into a Red Heart":
        "Birkaç kez ölürsen bir Altın Kalp belirir. Darbe alınca Altın Kalp, Kırmızı Kalbe dönüşür.",
    "The accolades, the collaborations with famous fairies, the lifetime achievement awards—I've never let it go to my head!":
        "Övgüler, ünlü perilerle çalışmalar, ömür boyu başarı ödülleri… Hiçbiri başımı döndürmedi!",
    "We'll leave THAT to your competition—the aspiring heroes who seek to outperform you at the [HIGHLIGHT]Cave of Trials[/HIGHLIGHT].":
        "ONU rakiplerine bırakalım. Kahraman adayları [HIGHLIGHT]Sınavlar Mağarası[/HIGHLIGHT]'nda seni geçmeye çalışıyor.",
    "They are obsessed with high-energy music that has a steady, danceable beat—also with the sport of [HIGHLIGHT]Kung Foot[/HIGHLIGHT].":
        "Temposu hiç düşmeyen, dans ettiren müziğe bayılırlar. Bir de [HIGHLIGHT]Kung Foot[/HIGHLIGHT]'a!",
    "I would aid you in your adventures, if you'll allow me, by giving you my [HIGHLIGHT]Fairy Powers[/HIGHLIGHT].":
        "İzin verirsen [HIGHLIGHT]Peri Güçlerimi[/HIGHLIGHT] sana verip maceralarında yardımcı olmak isterim.",
    "The teensy riots and hooliganism that followed warmed my heart. Flour pots were knocked over. Pails of milk were overturned.":
        "Ardından Teensy'ler ortalığı birbirine kattı. İçim ısındı doğrusu! Un kapları devrildi, süt kovaları döküldü.",
    "You don't understand - Dark Teensies could not wreak havoc on this scale. A far more powerful hand is at work here.":
        "Anlamıyorsun. Karanlık Teensy'ler bu kadar büyük bir yıkıma yol açamaz. Bu işin ardında çok daha güçlü biri var.",
    "Fear not! We are ALL rooting for you--Betilla, the um…the one Teensie at the Cave of Trials, you know, the thing…? OH! And the uh.. the other Teensie! The one who was…who had the…you know, she was carrying that…":
        "Korkma! HEPİMİZ arkandayız. Betilla, şey… Sınavlar Mağarası'ndaki Teensy, hani o var ya… Aa! Bir de öteki Teensy! Hani elinde… şey… onu taşıyan…",
    "This Teensy's job is to watch the door to the Land of the Livid Dead. In the light of the recent events, I would say he's not very good at it...":
        "Bu Teensy, Öfkeli Ölüler Diyarı'nın kapısını gözetliyor. Son olaylara bakılırsa işinde pek iyi sayılmaz…",
    "This fellow was the very first king of the Teensies a long time ago. A spell brought him back from his grave and now he spends his time droning on about how things were better back in the days...":
        "Bu adam çok eskiden Teensy'lerin ilk kralıydı. Bir büyüyle mezarından kalktı. Şimdi de durmadan eski günlerin ne kadar güzel olduğunu anlatıyor…",
    "Barbara's twin sister selected this dark look not to be mistaken for her sister, even if their fighting skills are equal. The two of them fighting together are like a hurricane unleashed!":
        "Barbara'nın ikizi, kız kardeşiyle karıştırılmamak için bu koyu kıyafeti seçti. İkisi de dövüşte birbiri kadar iyi. Omuz omuza savaştıklarında kasırga gibiler!",
    "This Teensy is so luminous that he glows in the dark. Very convenient to walk around at night in the Glade of Dreams.":
        "Bu Teensy karanlıkta bile ışıldıyor. Düşler Diyarı'nda gece dolaşırken çok işe yarıyor.",
    "Collect enough Lums in a painting to win its lucky ticket. The symbol lights up below the painting once you've earned it. Scratch it to get your surprise!":
        "Bir tabloda yeterince Lum toplayıp şans biletini kazan. Kazandığında tablonun altındaki simge yanar. Sürprizini görmek için bileti kazı!",
    "This groovy hero is an exclusive reward for players who competed in Rayman Legends Challenges App! He's a fierce competitor who wants to become the greatest champion in the Glade of Dreams!":
        "Bu havalı kahraman, Rayman Legends Challenges uygulamasında yarışan oyunculara özel bir ödül! Gözü kara bir yarışçı. Hedefi Düşler Diyarı'nın en büyük şampiyonu olmak!",
    "Connection succeeded. Waiting for the host...":"Bağlantı kuruldu. Ev sahibi bekleniyor…",
    "Hold":"Basılı tut",
    "Hold description":"Basılı tutma açıklaması",
    "Hold to complete action":"İşlem bitene kadar basılı tut",
    "Hold to skip a cinematic":"Ara sahneyi geçmek için basılı tut",
    "Hold to keep eating":"Yemeye devam etmek için basılı tut",
    "Hold to keep sprinting":"Koşmayı sürdürmek için basılı tut",
    "Hold to keep gliding":"Süzülmeyi sürdürmek için basılı tut",
    "Hold to ask Murphy to tickle":"Murphy'nin gıdıklaması için basılı tut",
    "Press once to sprint, press again to stop":"Koşmak için bir kez, durmak için tekrar bas",
    "Sprint":"Koş",
    "Obtain":"Al",
    "Change costume":"Kostüm değiştir",
    "New Costume!":"Yeni kostüm!",
    "Costume Most Worn":"En çok giyilen kostüm",
    "Little costume help, here?":"Kostüm konusunda biraz yardım eder misin?",
    "You can obtain the new costumes at the Boutique Magique!":"Yeni kostümleri Sihirli Dükkân'dan alabilirsin!",
    "Equip this new costume at Victor Velour’s Magic Boutique. Find him in the Glade of Dreams!":
        "Bu kostümü Victor Velour'un Sihirli Dükkânı'nda giyebilirsin. Onu Düşler Diyarı'nda bul!",
    "Quick Navigation":"Hızlı Geçiş",
    "Enter Quick Navigation":"Hızlı Geçişi aç",
    "Quick Navigation Teleport":"Hızlı Geçiş ile ışınlan",
    "Exit Quick Navigation / Fairy Radiance":"Hızlı Geçişten çık / Peri Işıltısı",
    "Fireworks Display":"Havai Fişek Gösterisi",
    "Save Slot":"Kayıt Yuvası",
    "Duplicate Save Slot":"Kayıt Yuvasını Kopyala",
    "Delete Save Slot":"Kayıt Yuvasını Sil",
    "Do you really want to delete Save Slot {0}?":"{0} numaralı kayıt yuvası silinsin mi?",
    "Do you really want to copy Save Slot {0} data on Save Slot {1}? This will overwrite all data present in Save Slot {1}.":
        "{0} numaralı kayıt {1} numaralı yuvaya kopyalansın mı? {1} numaralı yuvadaki veriler silinecek.",
    "Restart from checkpoint":"Kontrol noktasından başla",
    "RESTART FROM LAST CHECKPOINT":"SON KONTROL NOKTASINDAN BAŞLA",
    "Font Style":"Yazı Tipi",
    "The game's default font":"Varsayılan yazı tipi",
    "A more legible font":"Daha okunaklı yazı tipi",
    "Display subtitles":"Altyazıları göster",
    "Do not display subtitles":"Altyazıları gizle",
    "Subtitle Background":"Altyazı arka planı",
    "Do not display the speaker's name":"Konuşanın adını gizle",
    "Display the speaker's name":"Konuşanın adını göster",
    "Controller disconnected":"Oyun kumandasının bağlantısı kesildi",
    "The first Player's controller has been disconnected. Please connect it again to continue playing":
        "Birinci oyuncunun kumandası bağlantıyı kaybetti. Devam etmek için yeniden bağla.",
    "Keyboard Remapping":"Klavye tuşlarını değiştir",
    "Controller Remapping":"Kumanda tuşlarını değiştir",
    "Controller remapping":"Kumanda tuşlarını değiştir",
    "DualSense® wireless controller remapping":"DualSense® tuşlarını değiştir",
    "Select the input you want to use for \"{0}\"":"\"{0}\" için bir tuş seç",
    "This input is already in use for \"{0}\" do you want to overwrite it?":
        "Bu tuş zaten \"{0}\" için atanmış. Atama değiştirilsin mi?",
    "Exclusive Fullscreen":"Özel Tam Ekran",
    "Enter exclusive fullscreen":"Özel tam ekrana geç",
    "Borderless Window":"Kenarlıksız Pencere",
    "Display and graphics":"Ekran ve Grafikler",
    "Display mode":"Ekran modu",
    "Confirm display settings?":"Ekran ayarları onaylansın mı?",
    "Display of Ghosts":"Hayaletleri göster",
    "Display News":"Haberleri göster",
    "Adjust brightness":"Parlaklığı ayarla",
    "Adjust peak brightness level for HDR output":"HDR tepe parlaklığını ayarla",
    "Adjust maximum HDR brightness used by the UI":"Arayüzün en yüksek HDR parlaklığını ayarla",
    "Frame Generation":"Kare Üretimi",
    "Multi Frame Generation":"Çoklu Kare Üretimi",
    "Frame generation is disabled":"Kare üretimi kapalı",
    "Frame generation is disabled.":"Kare üretimi kapalı.",
    "Enable or disable frame generation and VSync":"Kare üretimini ve dikey eşitlemeyi aç veya kapat",
    "Generate frames using AMD FSR Frame Generation.":"AMD FSR ile ek kare üretir.",
    "Generate frames using NVIDIA DLSS Frame Generation.":"NVIDIA DLSS ile ek kare üretir.",
    "Generate frames using Intel XeSS Frame Generation.":"Intel XeSS ile ek kare üretir.",
    "HUD Display toggle":"Oyun arayüzünü aç veya kapat",
    "HUD elements regular display":"Varsayılan oyun arayüzü",
    "Display outline on players":"Oyuncuların dış hatlarını vurgula",
    "Display outline on gameplay elements":"Oyun öğelerinin dış hatlarını vurgula",
    "Unlock":"Kilidi aç",
    "Unlock level 5":"5. bölümün kilidini aç",
    "Unlock level 15":"15. bölümün kilidini aç",
    "Unlock level 30":"30. bölümün kilidini aç",
    "Unlock all Teensie Gates.":"Tüm Teensy kapılarının kilidini aç.",
    "Unlock Fairy Radiance.":"Peri Işıltısı'nın kilidini aç.",
    "Obtain 15 Charms in the Cave of Trials":"Sınavlar Mağarası'nda 15 tılsım topla",
    "Shoot Fireball / (Hold) Shoot Big Fireball":"Ateş topu at / (Basılı tut) Büyük ateş topu at",
    "Yes!":"Evet!","No!":"Hayır!","Hey!":"Hey!","Ouch!":"Ah!","Sigh…":"Of…","Gasp!":"Ah!",
    "Attack!":"Saldır!","Cool!":"Harika!","Ta dah!":"İşte!","Let's go!":"Hadi!",
    "Oh no!":"Eyvah!","Here!":"Burada!","Gooooal!":"Gooool!",
    "Please set me free and I'll help you to save all the Teensies!":"Beni kurtar, bütün Teensy'leri kurtarmana yardım edeyim!",
    "But please remember that if you are ever in need, you can call upon my help at any time.":
        "Yardıma ihtiyacın olursa beni her zaman çağırabilirsin.",
    "Maybe if SOME of us didn't jump so aggressively…":"Aramızdan BAZILARI böyle sert zıplamasaydı…",
    "May I say, Barbara, that while always brave, you have been ESPECIALLY so as of late?":
        "Barbara, hep cesurdun ama son zamanlarda özellikle gözü pek davranıyorsun.",
    "Many of them are convinced they are king, but only because none can recall otherwise.":
        "Birçoğu kendini kral sanıyor. Aksini hatırlayan da yok.",
    "We won't let you down, Betilla. I PROMISE.":"Seni yarı yolda bırakmayacağız, Betilla. SÖZ.",
    "Are you sure you want to restart from the last checkpoint? Any unsaved progress will be lost.":
        "Son kontrol noktasından başlansın mı? Kaydedilmemiş ilerleme silinir.",
    "From Rayman Legends Retold":"Rayman Legends Retold'dan","From Rayman Legends":"Rayman Legends'tan",
    "From Rayman":"Rayman'dan","From Rayman Origins":"Rayman Origins'ten",
    "From Rayman Adventures":"Rayman Adventures'tan","From Rayman Mini":"Rayman Mini'den",
    "From Rayman 2 the Great Escape":"Rayman 2'den",
    "From Rayman 3 Hoodlum Havoc":"Rayman 3'ten",
    "From Rayman Raving Rabbids":"Raving Rabbids'ten",
    "This setting is driven by the Quality preset above.":"Bu ayarı Kalite profili belirler.",
}
SHORTEN=(
    ("’","'"),("‘","'"),("  "," "),
    ("Röntgen izlenmiş yansıtma araştırmalarının","Işın izlemeli yansıma problarının"),
    ("yukarıdaki Kalite Öntanımlı tarafından yönlendirilir","Kalite profiline bağlıdır"),
    ("etkinleştirilmiş durumdadır","açık"),("devre dışı bırakılmıştır","kapalı"),
    ("devre dışı bırakıldı","kapatıldı"),("devre dışı bırakın","kapat"),("devre dışı bırak","kapat"),
    ("etkinleştirmek için","açmak için"),("etkinleştirin","aç"),("etkinleştir","aç"),
    ("seçeneğini kullanarak","seçeneğiyle"),("özelliğini kullanarak","özelliğiyle"),
    ("düğmesine basın","tuşuna bas"),("tuşuna basın","tuşuna bas"),("tuşuna basınız","tuşuna bas"),
    ("düğmesine basarak","tuşuyla"),("tuşuna basarak","tuşuyla"),
    ("tekrar tekrar","art arda"),("bir kez daha","yine"),
    ("herhangi bir","bir"),("yapmanız gerekiyor","yapman gerek"),
    ("gerekmektedir","gerekir"),("istediğiniz zaman","dilediğinde"),
    ("mümkün olduğunda","uygunsa"),("olduğundan emin olun","olmasına dikkat et"),
    ("emin misiniz?","emin misin?"),("kullanabilirsiniz","kullanabilirsin"),
    ("devam etmek için","ilerlemek için"),("çıkış yapmak","çıkmak"),
    ("işlemini gerçekleştirin","yap"),("gerçekleştirin","yap"),
    ("bir hedefe ulaşmak","hedefe ulaşmak"),("etkisini azaltmak için","azaltmak için"),
    ("çözünürlüğünü ayarlayın","çözünürlük"),
    ("seçebilirsiniz","seç"),("seçin.","seç."),("kullanmayın","kullanma"),
    ("edebilirsiniz","edebilirsin"),("atabilirsiniz","atabilirsin"),
    ("her seferinde","her defa"),("daha sonra tekrar","sonra yeniden"),
    ("tamamlayarak","bitirerek"),
    ("tamamladığında","bitirince"),("tamamlamanız","bitirmen"),
    ("tamamlayın","bitir"),("tamamladın","bitirdin"),("tamamla","bitir"),
    ("karşılaşma","maç"),("sizi bekliyor","seni bekliyor"),
    ("her oyuncu için","oyuncu başına"),
    ("oyuncu profili","profil"),("oyun ayarları","ayarlar"),
    ("bir video oyunu","bir oyun"),("video oyunları","oyunlar"),
    ("birden fazla","çok sayıda"),("zorlukları","sınavları"),
    ("görüntülenir","görünür"),("görüntülemek için","görmek için"),
    ("ilerlemesini","ilerlemeni"),("ilerleyeceksiniz","ilerlersin"),
    ("oynamanız","oynaman"),("oynayabilirsiniz","oynayabilirsin"),
    ("kaydedeceksiniz","kaydedersin"),("tutmanız gerekir","tut"),
    ("olduğunu unutmayın","olduğunu unutma"),("unutmayınız","unutma"),
    ("işaretledikten sonra","işaretleyince"),("seçtikten sonra","seçince"),
    ("modunu kullanarak","moduyla"),("saldırısını kullanmak","saldırmak"),
    ("üzerine basın","bas"),("üzerine tıklayın","tıkla"),
    ("tıkladığınızda","tıklayınca"),("girebilirsiniz","girebilirsin"),
    ("değiştirebilirsiniz","değiştirebilirsin"),("yükseltebilirsiniz","yükseltebilirsin"),
    ("hızını artırmak için","hızlanmak için"),("ihtiyacınız varsa","gerekirse"),
    ("son seviyesinde","son aşamada"),("müzik seviyesini","müzik sesini"),
    ("efektlerinin ses seviyesini","efekt sesini"),("ses seviyesini","sesini"),
    ("ilk önce","önce"),("daha sonrasında","sonra"),
    ("yenilenme oranı","yenileme hızı"),("çerçeve üretimi","kare üretimi"),
    ("süre boyunca","boyunca"),("süre içerisinde","sürede"),
    ("yerine getirin","yap"),("oyunda yer alan","oyundaki"),
    ("burada bulunan","buradaki"),("haritada bulunan","haritadaki"),
    ("ekranda yer alan","ekrandaki"),("özelleştirme seçenekleri","özelleştirme"),
    ("birlikte çalışır","birlikte işler"),("kontrol etmenizi sağlar","kontrol eder"),
    ("farklı bir","başka bir"),("herhangi bir şekilde","bir şekilde"),
    ("değiştirmek için kullanın","değiştirmek için kullan"),
    ("bir şeyler","bir şey"),("biraz daha fazla","biraz daha"),
    ("gibi görünüyor","gibi"),("yakınında bulunan","yakınındaki"),
    ("içerisinde","içinde"),("kullanılabilir durumda","kullanılabilir"),
    ("son derece","çok"),("tam anlamıyla","tam"),
    ("düzenlemenizi sağlar","düzenler"),("ayarlamanızı sağlar","ayarlar"),
    ("ayarlamak için seçin","ayarla"),("seçmek için basın","seçmek için bas"),
    ("basarak seçebilirsiniz","basarak seçebilirsin"),("zorunda kalacaksınız","gerekecek"),
    ("kaydınızı oluşturun","kayıt oluştur"),("daha önce hiç","hiç"),
    ("birbirleriyle","birbiriyle"),("sonuna kadar","sonuna dek"),
    ("gerekli olan","gereken"),("çok daha fazla","çok daha"),
    ("her zaman","daima"),("çok büyük bir","kocaman bir"),
    ("Aşağıdaki seçenekler","Bu seçenekler"),("daha fazla bilgi için","ayrıntılar için"),
    ("için kullanılır","içindir"),("olarak ayarlandığında","seçildiğinde"),
    ("raytraced","ışın izlemeli"),("bir oyun modu","bir mod"),
    ("Ödül olarak","Ödülün"),("oynamak için seçin","oynamak için seç"),
    ("oyunu kaydetmek için","kaydetmek için"),("hem de aynı zamanda","aynı zamanda"),
    ("işlemi yapmak için","işlem için"),("zamana sahip","zamanı var"),
)
OPTION_PREFIXES={
    "Adjust the volume of ":"Ses düzeyi: ",
    "Adjust the sound volume of ":"Ses düzeyi: ",
    "Set the volume of ":"Ses düzeyi: ",
    "Set the resolution of ":"Çözünürlük: ",
}
OPTION_NAMES={
    "the Menu Narrator":"Menü anlatıcısı","sound effects":"Efektler",
    "music":"Müzik","voices":"Konuşmalar","the game":"Oyun",
    "the raytraced reflection probes":"Işın izlemeli yansıma probları",
}
ARGUMENT_RE = re.compile(r"^Hold (\{\d+\}) to (.+)$|^Press (\{\d+\}) to (.+)$",re.I)
ACTIONS={"jump":"Zıpla","attack":"Saldır","hit":"Vur","punch":"Yumruk at",
         "glide":"Süzül","enter":"Gir","exit":"Çık","swim":"Yüz",
         "shoot":"Ateş et","sprint":"Hızlan","inhale":"İçine çek","run":"Koş",
         "perform a wallrun":"Duvarda koş","climb":"Tırman","slide":"Kay",
         "open the map":"Haritayı aç","interact":"Etkileşime geç"}
   
def polish(source: str, previous: str) -> str:
    if source in PREFERRED:
        return PREFERRED[source]
    indicators=[]
    def collect(m: re.Match) -> str:
        indicators.append(m.group())
        return "{"+str(len(indicators)-1)+"}"
    layout=sdf.TOKENS.sub(collect,source.strip()).replace("\r\n","\n")
    if layout in PROMPTS:
        newline="\r\n" if "\r\n" in source else "\n"
        return PROMPTS[layout].format(*indicators).replace("\n",newline)
    match=ARGUMENT_RE.fullmatch(layout)
    if match:
        hold=bool(match.group(1))
        variable,action=(match.group(1),match.group(2)) if hold else (match.group(3),match.group(4))
        action=action.removesuffix(".").casefold()
        if action in ACTIONS:
            return (variable+": "+ACTIONS[action]+(" (basılı tut)" if hold else "")).format(*indicators)
    for head,new in OPTION_PREFIXES.items():
        if source.startswith(head):
            first,separator,description=source[len(head):].partition("\r\n\r\n")
            name=OPTION_NAMES.get(first.rstrip("."))
            if name:
                return new+name+(("\r\n\r\nBu ayarı Kalite profili belirler.") if description else "")
    return previous

def compact_part(value):
    for before,after in SHORTEN:
        value=value.replace(before,after)
    # Remove the optional dialogue dash when the source did not use one elsewhere in caller.
    return value

def compact(source: str, translated: str) -> str:
    pieces=[]
    position=0
    for token in sdf.TOKENS.finditer(translated):
        pieces.extend((compact_part(translated[position:token.start()]),token.group()))
        position=token.end()
    pieces.append(compact_part(translated[position:]))
    result="".join(pieces)
    if result.startswith("- ") and not source.startswith("- "):
        result=result[2:]
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("translations",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--data",type=Path,default=sdf.GAME_DATA)
    args=parser.parse_args()
    previous=parse_translation(args.translations.read_text(encoding="utf-8-sig"))
    _,_,raw=sdf.get_text_files(args.data)
    generated={}
    for name,data in raw.items():
        source=sdf.texts(name,data)
        candidate={}
        saved=0
        guards=0
        for key,actual in source.items():
            if sdf.PSCRIPT.match(actual.lstrip()):
                continue
            if key not in previous[name] and actual not in PREFERRED:
                continue
            old_value=previous[name].get(key,actual)
            new=compact(actual,polish(actual,old_value))
            try:
                sdf.validate_text(actual,new)
            except ValueError:
                try:
                    sdf.validate_text(actual,old_value)
                except ValueError:
                    guards+=1
                    continue
                new=old_value
            if new!=actual:
                candidate[key]=new
            saved+=len(old_value.encode())-len(new.encode())
        generated[name]=candidate
        rows=[[key,candidate.get(key,text)] for key,text in source.items()]
        estimated_growth=sum(len(y.encode())-len(source[x].encode()) for x,y in rows)
        print(name,"changes",len(candidate),"protected originals",guards,
              "savings",saved,"net bytes before serialization",estimated_growth,flush=True)
    args.output.write_text(translation_json(generated),encoding="utf-8")

if __name__=="__main__":
    main()

