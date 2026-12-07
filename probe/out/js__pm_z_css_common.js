// PopUp Image
jQuery(document).ready(function($) {
	
	$('.lightbox_trigger').click(function(e) {
		e.preventDefault();
		var image_href = $(this).attr("href");
		if ($('#lightbox').length > 0) { 
			$('#content').html('<img src="' + image_href + '" />');
			$('#lightbox').show();
		}	
		else { 
			var lightbox = 
			'<div id="lightbox">' +
				'<p>Click to close</p>' +
				'<div id="content">' + 
					'<img src="' + image_href +'" />' +
				'</div>' +	
			'</div>';
			$('body').append(lightbox);
		}
		
	});
});

// Tab Menu
$(function () {

    $(".tab_content").hide();
    $(".tab_content:first").show();

    $("ul.tabs li").click(function () {
        $("ul.tabs li").removeClass("active").css("color", "#666");
        //$(this).addClass("active").css({"color": "darkred","font-weight": "bolder"});
        $(this).addClass("active").css("color", "#000");
        $(".tab_content").hide()
        var activeTab = $(this).attr("rel");
        $("#" + activeTab).fadeIn()
    });
});

// Tab Menu 2
$(function () {

    $(".tab_content2").hide();
    $(".tab_content2:nth-child(6)").show();

    $("ul.tabs2 li").click(function () {
        $("ul.tabs2 li").removeClass("active").css("color", "#666");
        $(this).addClass("active").css("color", "#FFF");
        $(".tab_content2").hide()
        var activeTab = $(this).attr("rel");
        $("#" + activeTab).fadeIn()
    });
});
