// console.log("sindhi app javascript loaded")

// if(frappe.user.has_role("Doctor") == true){
//     $(".page-head .page-head-content").hide();
// }

setTimeout(() => {
    frappe.realtime.on("notification", (data) => {
        console.log(data)
        frappe.call({
            method:"sindhiapp.api.go_to_notification_log",
            callback: function(r) {
                console.log(r.message)
                var dt=r.message[0].document_type
                var dn=r.message[0].document_name
                // frappe.set_route('Form', dt, dn);
                frappe.utils.play_sound('alert');
                const audio = new Audio("https://demo10.vcto.in/files/Hello%20Maa%20Health%20and.mp3");
                audio.play();
                var dialog = new frappe.ui.Dialog({
                    title: 'Notification',
                    fields: [{'fieldname': 'ht', 'fieldtype': 'HTML'},],
                    primary_action: function() {
                        frappe.set_route('Form', dt, dn);
                        dialog.hide();
                    },
                    primary_action_label: 'Open Document',
                    secondary_action: function() {
                        dialog.hide();
                    },
                    secondary_action_label: 'Cancel',
                });
                dialog.fields_dict.ht.$wrapper.html('<span style="font-size: 24px;">'+ r.message[0].subject +'</span>');
                dialog.show();
                // notifyMe()
            }
        })
        // frappe.msgprint({
        //     title: __('Notification'),
        //     message: __('New Notification Recevied'),
        //     primary_action:{
        //         action(values) {
        //             console.log(values);
        //         }
        //     }
        // });
    });
}, 1000);